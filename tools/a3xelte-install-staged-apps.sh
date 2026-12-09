#!/bin/bash
# a3xelte-install-staged-apps.sh IMAGE [reseed] - install iOS's removable apps into an A4 root image (host only, run as root).
#
# Why: on a restored iPhone, DataMigration's SystemAppMigrator.migrator installs the apps
# in /private/var/staged_system_apps (Weather, Calculator, Maps, ... 32 on 20H392) on the first
# boot. tools/sweet-root-tweaks.py presets com.apple.migration LastSystemVersion so DataMigration
# does not run its plugins, so the migrator never runs: boot 13's USERDATA had no
# containers/Bundle/Application, installd logged no installs (STATUS.md, boot 13).
#
# What: each staged NAME.app moves to /Applications/NAME.app (root:wheel, like the stock
# system apps), unless /Applications already has it. LaunchServices registers /Applications
# apps as system apps (not deletable) when it builds its database, so every
# *com.apple.LaunchServices-*.csstore under /private/var is removed (20H392: in
# mobile/Containers/Data/InternalDaemon/UUID/Library/Caches) when an app moved, or with `reseed`: the next boot
# reseeds it (about 17-20 min on this phone, Apple logo; do not interrupt).
# Works on a fresh root image and on a USERDATA copy pulled from the phone
# (tools/a3xelte-pull-userdata.sh). Idempotent. Touches only IMAGE.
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
staged=$mnt/private/var/staged_system_apps
moved=0
for app in "$staged"/*.app; do
    [[ -d $app ]] || continue
    name=$(basename "$app")
    if [[ -e $mnt/Applications/$name ]]; then
        echo "kept   /Applications/$name (already there)"
        continue
    fi
    mv "$app" "$mnt/Applications/$name"
    chown -R 0:0 "$mnt/Applications/$name"
    moved=$((moved + 1))
    echo "moved  $name"
done
echo "$moved app(s) moved to /Applications"
if (( moved )) || [[ ${2:-} == reseed ]]; then
    while IFS= read -r -d '' f; do
        rm -f "$f"
        echo "removed ${f#"$mnt"} (LaunchServices reseeds on the next boot)"
    done < <(find "$mnt/private/var" -name '*com.apple.LaunchServices-*.csstore*' -print0 2>/dev/null)
fi
umount "$mnt"
fsck_out=$(fsck.hfsplus -f -y "$img" || true)
echo "$fsck_out" | tail -3
grep -q 'appears to be OK' <<<"$fsck_out"
