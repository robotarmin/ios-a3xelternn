#!/bin/bash
# a3xelte-install-staged-apps.sh IMAGE HELPER - install iOS's removable apps (Weather, Calculator, Maps, ...
# 32 on 20H392) into an A4 root image or a USERDATA copy from the phone, offline, as normal
# deletable apps (host only, run as root). Touches only IMAGE.
#
# On a restored iPhone, DataMigration's SystemAppMigrator.migrator installs the apps staged in
# /private/var/staged_system_apps through installd on the first boot. tools/sweet-root-tweaks.py
# presets com.apple.migration LastSystemVersion so DataMigration does not run on our boots, so this
# writes installd's result instead: tools/a3xelte-install-staged-apps.py (bundle and data
# containers, BundleMetadata.plist, containermanagerd code-signing rows; details there) and
# precomputes one LaunchServices registration record per app. The existing LaunchServices
# database is kept (a rebuild costs the phone 17-20 min): HELPER (the signed
# userland/a3xelte-register-apps binary from the ios-helper workflow) is installed as
# /usr/libexec/a3xelte-register-apps with a RunAtLoad launchd job that registers the
# precomputed records once and then renames the manifest to register-apps.done.
# com.apple.migration.plist is (re)written as sweet-root-tweaks.py does, so no migration runs.
set -euo pipefail
img=${1:?usage: $0 IMAGE HELPER}
helper=${2:?usage: $0 IMAGE HELPER}
file "$helper" | grep -q 'Mach-O 64-bit.*arm64' || { echo "$helper: not an arm64 Mach-O" >&2; exit 1; }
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
install -o 0 -g 0 -m 0755 "$helper" "$mnt/usr/libexec/a3xelte-register-apps"
python3 -I - "$mnt/System/Library/xpc/launchd.plist" <<'EOF'
import os, plistlib, sys
p = sys.argv[1]
st = os.stat(p)
d = plistlib.load(open(p, 'rb'))
log = '/private/var/root/Library/a3xelte/register-apps.log'
d['LaunchDaemons']['/System/Library/LaunchDaemons/com.a3xelte.register-apps.plist'] = {
    'Label': 'com.a3xelte.register-apps',
    'ProgramArguments': ['/usr/libexec/a3xelte-register-apps'],
    'RunAtLoad': True, 'StandardOutPath': log, 'StandardErrorPath': log}
with open(p, 'wb') as f:
    plistlib.dump(d, f, fmt=plistlib.FMT_BINARY)
os.chown(p, st.st_uid, st.st_gid)
os.chmod(p, st.st_mode & 0o7777)
print('launchd.plist: com.a3xelte.register-apps job (RunAtLoad)')
EOF
n=$(find "$mnt/private/var" -name '*com.apple.LaunchServices-*.csstore' | wc -l)
echo "LaunchServices stores kept: $n"
umount "$mnt"
fsck_out=$(fsck.hfsplus -f -y "$img" || true)
echo "$fsck_out" | tail -3
grep -q 'appears to be OK' <<<"$fsck_out"
