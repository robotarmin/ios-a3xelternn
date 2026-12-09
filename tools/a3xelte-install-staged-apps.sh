#!/bin/bash
# a3xelte-install-staged-apps.sh IMAGE - let iOS install its removable apps on the next boot,
# the way a restored iPhone does (host only, run as root). Works on a fresh A4 root image and on
# a USERDATA copy pulled from the phone (tools/a3xelte-pull-userdata.sh). Touches only IMAGE.
#
# On a restored iPhone the removable apps (Weather, Calculator, Maps, ... 32 on 20H392) sit in
# /private/var/staged_system_apps; on the first boot datamigrator finds no
# com.apple.migration.plist LastSystemVersion, runs its DataClassMigrators, and
# SystemAppMigrator.migrator installs each staged app through installd as a normal, deletable
# app in /private/var/containers/Bundle/Application. tools/sweet-root-tweaks.py (SWEET donor)
# presets LastSystemVersion "so DataMigration does not run for an hour on every boot", so the
# migrator never ran: boot 13's USERDATA had no Bundle/Application and installd logged no installs
# (STATUS.md). This removes /private/var/mobile/Library/Preferences/com.apple.migration.plist, so
# the next boot migrates like a restore; datamigrator writes the file again when it finishes.
# The staged apps must still be in /private/var/staged_system_apps (checked).
# Expect a long first boot (migration plus 32 installs and the LaunchServices updates).
set -euo pipefail
img=${1:?usage: $0 IMAGE}
[[ $EUID == 0 ]] || { echo "run as root" >&2; exit 2; }
mnt=$(mktemp -d)
trap 'mountpoint -q "$mnt" && umount "$mnt"; rmdir "$mnt"' EXIT
# A USERDATA copy from the phone is never cleanly unmounted (boot 13 copy: hard-link count and
# volume header minor repairs, catalog/bitmap clean); Linux mounts that read only.
fsck.hfsplus -f -y "$img" | grep -v 'Illegal name' || true
mount -t hfsplus -o loop,force "$img" "$mnt"
[[ -f $mnt/sbin/launchd ]] || { echo "no /sbin/launchd in $img" >&2; exit 1; }
n=$(find "$mnt/private/var/staged_system_apps" -mindepth 1 -maxdepth 1 -name '*.app' | wc -l)
echo "$n staged app(s) in /private/var/staged_system_apps"
(( n )) || { echo "nothing staged to install" >&2; exit 1; }
pref=$mnt/private/var/mobile/Library/Preferences/com.apple.migration.plist
if [[ -e $pref ]]; then
    rm -f "$pref"
    echo "removed com.apple.migration.plist: the next boot runs DataMigration as after a restore"
else
    echo "no com.apple.migration.plist: DataMigration already runs on the next boot"
fi
umount "$mnt"
fsck_out=$(fsck.hfsplus -f -y "$img" || true)
echo "$fsck_out" | tail -3
grep -q 'appears to be OK' <<<"$fsck_out"
