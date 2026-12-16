#!/bin/bash
# a3xelte-a4-root.sh IMAGE [OWNER] [STOCK_LAUNCHD_PLIST] - turn tools/mkiosroot.sh output into the A4 root (host only).
# Run as root (pkexec/sudo): iOS UID/GID values are part of the boot contract.
#
#  1. tools/sweet-root-tweaks.py: the userland changes that took SWEET to the home screen
#     (no _PanicOnCrash, CommCenter-noncellular instead of the baseband job, containers, Setup/migration skipped, audio).
#  2. SpringBoard and backboardd keep launchd's stock output (no StandardOut/ErrorPath):
#     a /dev/console redirect stops launchd from starting backboardd (SWEET donor notes, in git history,
#     boot 0047n; seen again here: hwlogs/a4-root-20261208-225250, no exec backboardd),
#     and SpringBoard then loops without a display. Removes the redirect if present.
#  3. bluetoothd / fairplayd.H2 / fairplaydeviceidentityd jobs are kept. cd05963 dropped them
#     (restart loops); boot 9 then stalled on the Apple logo with no PosterBoard
#     (hwlogs/a4-ldo33-20261209-090059). With STOCK_LAUNCHD_PLIST (the OS dmg's
#     System/Library/xpc/launchd.plist) any of them missing from IMAGE is copied back.
#  4. fsck.hfsplus verify (-y; see the note at the end on -n); image handed back to OWNER (default: the pkexec caller).
# Idempotent. Touches only IMAGE.
set -euo pipefail
img=${1:?usage: $0 IMAGE [OWNER]}
owner=${2:-${PKEXEC_UID:-${SUDO_UID:-}}}
stock=${3:-}
[[ -z $stock || -f $stock ]] || { echo "no file $stock" >&2; exit 1; }
[[ $EUID == 0 ]] || { echo "run as root" >&2; exit 2; }
root=$(cd "$(dirname "$0")/.." && pwd)
mnt=$(mktemp -d)
trap 'mountpoint -q "$mnt" && umount "$mnt"; rmdir "$mnt"' EXIT
fsck.hfsplus -f -y "$img" | grep -v 'Illegal name' || true
mount -t hfsplus -o loop,force "$img" "$mnt"
[[ -f $mnt/sbin/launchd && $(stat -c %u "$mnt/sbin/launchd") == 0 ]] || { echo "no root-owned /sbin/launchd in $img" >&2; exit 1; }
python3 -I "$root/tools/sweet-root-tweaks.py" "$mnt"
plist=$mnt/System/Library/xpc/launchd.plist
read -r uid gid mode < <(stat -c '%u %g %a' "$plist")
python3 -I - "$plist" "$mnt/launchd.plist.new" "$stock" <<'EOF'
import plistlib, sys
src, dst, stock = sys.argv[1:]
p = plistlib.load(open(src, 'rb'))
# Restore jobs an earlier run of this script removed (cd05963). They restart-loop
# without hardware (boot 7: 101 bluetoothd, 111 fairplayd.H2 execs in ~20 min), but
# without them boot 9 never reached the lock screen.
keep = ('com.apple.bluetoothd', 'com.apple.fairplayd.H2', 'com.apple.fairplaydeviceidentityd')
if stock:
    s = plistlib.load(open(stock, 'rb'))['LaunchDaemons']
    for k, j in s.items():
        if j.get('Label') in keep and k not in p['LaunchDaemons']:
            p['LaunchDaemons'][k] = j
            print('restored launchd job', j['Label'])
missing = [l for l in keep if l not in {j.get('Label') for j in p['LaunchDaemons'].values()}]
if missing:
    print('WARNING: launchd jobs missing (give STOCK_LAUNCHD_PLIST):', ' '.join(missing))
for job in p['LaunchDaemons'].values():
    if job.get('Label') in ('com.apple.SpringBoard', 'com.apple.backboardd'):
        for k in ('StandardOutPath', 'StandardErrorPath'):
            job.pop(k, None)
        env = job.get('EnvironmentVariables', {})
        for k in ('OS_ACTIVITY_DT_MODE', 'CFLOG_FORCE_STDERR'):
            env.pop(k, None)
        if 'EnvironmentVariables' in job and not env:
            del job['EnvironmentVariables']
        print(job['Label'], 'StandardOutPath', job.get('StandardOutPath'), 'env', job.get('EnvironmentVariables'))
plistlib.dump(p, open(dst, 'wb'), fmt=plistlib.FMT_BINARY)
EOF
mv "$mnt/launchd.plist.new" "$plist"
chown "$uid:$gid" "$plist"; chmod "$mode" "$plist"
# Optional: install the SSH userland built by .github/workflows/sshd.yml
# (A3_SSHD_STAGE = extracted artifact, A3_SSHD_PUBKEY = developer public key).
if [[ -n ${A3_SSHD_STAGE:-} ]]; then
	[[ -n ${A3_SSHD_PUBKEY:-} ]] || { echo "A3_SSHD_STAGE set but A3_SSHD_PUBKEY missing" >&2; exit 1; }
	"$root/tools/a3xelte-ios-sshd-inject.sh" --mnt "$mnt" "$A3_SSHD_STAGE" "$A3_SSHD_PUBKEY"
fi
df -h "$mnt"
umount "$mnt"
fsck.hfsplus -f -y "$img" | grep -v 'Illegal name' || true   # repairs Linux-side name forms
# Linux hfsplus updates only the primary volume header on unmount, leaving the
# alternate copy (1024 bytes before the end) with old counts. Copy primary ->
# alternate so both agree, as XNU's own unmount would leave them.
python3 -I - "$img" <<'PY'
import os, sys
p = sys.argv[1]; n = os.path.getsize(p)
with open(p, 'r+b') as f:
    f.seek(1024); h = f.read(512)
    assert h[:2] in (b'H+', b'HX'), h[:2]
    f.seek(n - 1024); f.write(h)
PY
# Final verify with -y: hfsprogs 540.1's -n mode reports "Volume header needs minor repair
# ... invalid primary VHB result 35" (EDEADLK re-reading block 2) on every journaled
# volume, even one fresh from mkfs.hfsplus -J; -y reads the same structures correctly.
# (No `tee /dev/stderr`: reopening stderr truncates a redirected log file.)
fsck_out=$(fsck.hfsplus -f -y "$img" || true); echo "$fsck_out"
grep -q 'appears to be OK' <<<"$fsck_out" || { echo "fsck not clean" >&2; exit 1; }
[[ -n $owner ]] && chown "$owner" "$img"
sha256sum "$img"
