#!/bin/bash
# a3xelte-a4-root.sh IMAGE [OWNER] - turn tools/mkiosroot.sh output into the A4 root (host only).
# Run as root (pkexec/sudo): iOS UID/GID values are part of the boot contract.
#
#  1. tools/sweet-root-tweaks.py: the userland changes that took SWEET to the home screen
#     (no _PanicOnCrash, no CommCenter, containers, Setup/migration skipped, audio).
#  2. tools/patch-launchd-plist.py: SpringBoard and backboardd stdout/stderr (and their
#     os_log/NSLog mirrors) to /dev/console, so the a5log SYSTEM ring records why they die.
#  3. fsck.hfsplus verify (-y; see the note at the end on -n); image handed back to OWNER (default: the pkexec caller).
# Idempotent. Touches only IMAGE.
set -euo pipefail
img=${1:?usage: $0 IMAGE [OWNER]}
owner=${2:-${PKEXEC_UID:-${SUDO_UID:-}}}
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
python3 -I "$root/tools/patch-launchd-plist.py" "$plist" "$mnt/launchd.plist.new" \
    com.apple.SpringBoard com.apple.backboardd
mv "$mnt/launchd.plist.new" "$plist"
chown "$uid:$gid" "$plist"; chmod "$mode" "$plist"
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
fsck.hfsplus -f -y "$img" | tee /dev/stderr | grep -q 'appears to be OK' || { echo "fsck not clean" >&2; exit 1; }
[[ -n $owner ]] && chown "$owner" "$img"
sha256sum "$img"
