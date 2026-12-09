#!/bin/bash
# a3xelte-install-staged-apps.sh IMAGE - install iOS's removable apps (Weather, Calculator, Maps, ...
# 32 on 20H392) into an A4 root image or a USERDATA copy from the phone, offline, as normal
# deletable apps (host only, run as root). Touches only IMAGE.
#
# On a restored iPhone, DataMigration's SystemAppMigrator.migrator installs the apps staged in
# /private/var/staged_system_apps through installd on the first boot. tools/sweet-root-tweaks.py
# presets com.apple.migration LastSystemVersion so DataMigration does not run on our boots, so this
# writes installd's result instead: tools/a3xelte-install-staged-apps.py (bundle and data
# containers, BundleMetadata.plist, containermanagerd code-signing rows; details there). Then every
# *com.apple.LaunchServices-*.csstore is removed so the next boot rebuilds the LaunchServices
# database from installd's container scan (about 17-20 min on the Apple logo; do not interrupt).
# com.apple.migration.plist is (re)written as sweet-root-tweaks.py does, so no migration runs.
set -euo pipefail
img=${1:?usage: $0 IMAGE}
[[ $EUID == 0 ]] || { echo "run as root" >&2; exit 2; }
root=$(cd "$(dirname "$0")/.." && pwd)
mnt=$(mktemp -d)
trap 'mountpoint -q "$mnt" && umount "$mnt"; rmdir "$mnt"' EXIT
# A USERDATA copy from the phone is never cleanly unmounted (boot 13 copy: hard-link count and
# volume header minor repairs, catalog/bitmap clean); Linux mounts that read only.
fsck.hfsplus -f -y "$img" | grep -v 'Illegal name' || true
mount -t hfsplus -o loop,force "$img" "$mnt"
[[ -f $mnt/sbin/launchd ]] || { echo "no /sbin/launchd in $img" >&2; exit 1; }
python3 -I "$root/tools/a3xelte-install-staged-apps.py" "$mnt"
pref=$mnt/private/var/mobile/Library/Preferences/com.apple.migration.plist
if [[ ! -e $pref ]]; then
    python3 -I - "$pref" <<'EOF'
import os, plistlib, sys
p = sys.argv[1]
with open(p, 'wb') as f:
    plistlib.dump({'LastSystemVersion': '20H392',
                   'DMUserDataDisposition': {'SyntheticDidUpgrade': False, 'buildVersion': '20H392'}}, f)
os.chown(p, 501, 501)
os.chmod(p, 0o600)
EOF
    echo "restored com.apple.migration.plist (no DataMigration on the next boot)"
fi
while IFS= read -r -d '' f; do
    rm -f "$f"
    echo "removed ${f#"$mnt"} (LaunchServices rebuilds on the next boot)"
done < <(find "$mnt/private/var" -name '*com.apple.LaunchServices-*.csstore*' -print0 2>/dev/null)
umount "$mnt"
fsck_out=$(fsck.hfsplus -f -y "$img" || true)
echo "$fsck_out" | tail -3
grep -q 'appears to be OK' <<<"$fsck_out"
