#!/bin/bash
# a3xelte-a4-root.sh IMAGE [OWNER] - turn tools/mkiosroot.sh output into the A4 root (host only).
# Run as root (pkexec/sudo): iOS UID/GID values are part of the boot contract.
#
#  1. tools/sweet-root-tweaks.py: the userland changes that took SWEET to the home screen
#     (no _PanicOnCrash, no CommCenter, containers, Setup/migration skipped, audio).
#  2. tools/patch-launchd-plist.py: SpringBoard and backboardd stdout/stderr (and their
#     os_log/NSLog mirrors) to /dev/console, so the a5log SYSTEM ring records why they die.
#  3. fsck.hfsplus verify; image handed back to OWNER (default: the pkexec caller).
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
fsck.hfsplus -f -y "$img" | grep -v 'Illegal name' || true
fsck.hfsplus -f -n "$img"
[[ -n $owner ]] && chown "$owner" "$img"
sha256sum "$img"
