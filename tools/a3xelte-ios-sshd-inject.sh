#!/bin/bash
# a3xelte-ios-sshd-inject.sh IMAGE STAGE [AUTHORIZED_KEYS]
# a3xelte-ios-sshd-inject.sh --mnt MOUNTPOINT STAGE [AUTHORIZED_KEYS]
#
# Install the macOS-CI SSH userland (userland/a3xelte-sshd/build.sh, artifact
# `a3xelte-sshd`) into an HFS+ iOS root image:
#
#   /bin/dash, /bin/sh -> dash, /bin/{ls,cp,mv,rm,cat,mkdir,chmod,ln,kill,
#   killall,uname,launchctl}
#   /usr/local/bin/{dropbear,dropbearkey}
#   /private/etc/dropbear/dropbear_{ed25519,rsa}_host_key   (0600)
#   /private/var/root/.ssh/authorized_keys                  (0600)
#   /private/etc/{master.passwd,passwd}: root shell /bin/sh
#   /private/etc/shells: /bin/sh, /bin/dash
#   /System/Library/LaunchDaemons/com.a3xelte.sshd.plist
#
# The image is mounted read-write with Linux hfsplus (force), the same way
# tools/a3xelte-a4-root.sh edits it, and the alternate volume header is copied
# back before fsck so XNU sees consistent counts.  Idempotent.
#
# A3_SSHD_HOSTKEYS=DIR seeds a fresh image with the phone's existing host key
# pair (dropbear_ed25519_host_key, dropbear_rsa_host_key); keys already in the
# image are always kept, so known_hosts survives userland rebuilds.
#
# Run as root.  IMAGE is the *phone's* USERDATA image, not the clean
# out/a4/ios-root.img, unless you intend to lose the on-phone state
# (LaunchServices database, installed apps, poster store).
set -euo pipefail

usage() { sed -n '2,22p' "$0" >&2; exit 2; }
[[ $# -ge 2 ]] || usage
if [[ $1 == --mnt ]]; then
	[[ $# -ge 3 ]] || usage
	mnt=$2; stage=$3; pubkey=${4:-}
else
	[[ $# -ge 2 ]] || usage
	img=$1; stage=$2; pubkey=${3:-}
	mnt=
fi
[[ -d $stage ]] || { echo "no stage directory $stage" >&2; exit 1; }
[[ -x $stage/bin/dash ]] || { echo "$stage is not a build.sh output (no bin/dash)" >&2; exit 1; }
[[ -n $pubkey ]] || pubkey=${HOME}/.ssh/id_ed25519.pub
[[ -s $pubkey ]] || { echo "no authorized_keys source: $pubkey" >&2; exit 1; }

install_into() {  # install_into MOUNTPOINT
	local m=$1 f
	# Dropbear and its host keys (generated offline on the macOS runner).
	install -d -m 0755 "$m/usr/local/bin" "$m/private/etc/dropbear" \
		"$m/private/var/log" "$m/private/var/run"
	install -m 0755 "$stage/usr/local/bin/dropbear" "$m/usr/local/bin/dropbear"
	install -m 0755 "$stage/usr/local/bin/dropbearkey" "$m/usr/local/bin/dropbearkey"
	[[ -f $stage/usr/local/bin/dropbear-scp ]] && \
		install -m 0755 "$stage/usr/local/bin/dropbear-scp" "$m/usr/local/bin/dropbear-scp"
	# Host keys are the phone's identity: keep the ones already in the image
	# so re-injecting a rebuilt userland does not invalidate known_hosts.
	# A3_SSHD_HOSTKEYS can seed a fresh image with the phone's existing pair.
	hostkeys=${A3_SSHD_HOSTKEYS:-}
	for k in ed25519 rsa; do
		if [ -s "$m/private/etc/dropbear/dropbear_${k}_host_key" ]; then
			echo "keeping existing $k host key"
		elif [ -n "$hostkeys" ] && [ -s "$hostkeys/dropbear_${k}_host_key" ]; then
			install -m 0600 "$hostkeys/dropbear_${k}_host_key" \
				"$m/private/etc/dropbear/dropbear_${k}_host_key"
		else
			install -m 0600 "$stage/private/etc/dropbear/dropbear_${k}_host_key" \
				"$m/private/etc/dropbear/dropbear_${k}_host_key"
		fi
	done

	# Shell and the tools the stock image lacks.
	install -m 0755 "$stage/bin/dash" "$m/bin/dash"
	ln -sfn dash "$m/bin/sh"
	for f in ls cp mv rm cat mkdir chmod ln kill killall uname launchctl; do
		[[ -x $stage/bin/$f ]] || { echo "missing $stage/bin/$f" >&2; exit 1; }
		install -m 0755 "$stage/bin/$f" "$m/bin/$f"
	done

	# root: key-only SSH into /bin/sh.
	install -d -m 0700 "$m/private/var/root/.ssh"
	install -m 0600 "$pubkey" "$m/private/var/root/.ssh/authorized_keys"

	# Procursus management overlay (coreutils, nano/less, plutil, uicache,
	# network tools, sftp-server, dylibs, terminfo) built by build.sh.
	for d in usr/bin usr/sbin usr/lib usr/libexec usr/share; do
		[[ -d $stage/$d ]] || continue
		install -d -m 0755 "$m/$d"
		cp -a "$stage/$d/." "$m/$d/"
	done

	# Procursus sbreload lacks launchd's stop entitlement; SpringBoard's
	# launchd job restarts it, so a TERM is the same UI reload.
	install -d -m 0755 "$m/usr/bin"
	cat > "$m/usr/bin/sbreload" <<'SBRELOAD'
#!/bin/sh
exec /bin/killall -TERM SpringBoard
SBRELOAD
	chmod 0755 "$m/usr/bin/sbreload"

	# Login environment.
	install -d -m 0755 "$m/private/var/root"
	cat > "$m/private/var/root/.profile" <<'PROFILE'
export PATH=/bin:/usr/bin:/usr/sbin:/usr/local/bin
export TERM=xterm-256color
export EDITOR=nano
PROFILE
	chmod 0644 "$m/private/var/root/.profile"

	# DHCP fallback: keep en0 reachable on the developer LAN.
	cat > "$m/usr/local/bin/en0-fallback.sh" <<'FALLBACK'
#!/bin/sh
PATH=/bin:/usr/bin:/usr/sbin:/usr/local/bin
export PATH
i=0
while [ $i -lt 15 ]; do
	/usr/sbin/ifconfig en0 >/dev/null 2>&1 && break
	/usr/bin/sleep 2
	i=$((i + 1))
done
/usr/bin/sleep 10
if /usr/sbin/ifconfig en0 2>/dev/null | /usr/bin/grep -q 'inet '; then
	exit 0
fi
/usr/sbin/ifconfig en0 192.168.0.67 netmask 255.255.255.0 up ||
	/usr/sbin/ipconfig set en0 INFORM 192.168.0.67
FALLBACK
	chmod 0755 "$m/usr/local/bin/en0-fallback.sh"

	# The root line must name the new shell (and the home dropbear reads keys from).
	for f in private/etc/master.passwd private/etc/passwd; do
		[[ -f $m/$f ]] || continue
		awk -F: 'BEGIN { OFS = ":" }
			$1 == "root" { $6 = "/var/root"; $7 = "/bin/sh"; found = 1 }
			{ print }
			END { exit found ? 0 : 1 }' "$m/$f" > "$m/$f.new"
		mv "$m/$f.new" "$m/$f"
		chmod 0644 "$m/$f"
	done

	# /etc/shells is missing from the stock image.
	touch "$m/private/etc/shells"
	grep -qx '/bin/sh' "$m/private/etc/shells" || echo '/bin/sh' >> "$m/private/etc/shells"
	grep -qx '/bin/dash' "$m/private/etc/shells" || echo '/bin/dash' >> "$m/private/etc/shells"
	chmod 0644 "$m/private/etc/shells"

	# launchd job: foreground dropbear, stderr into the iOS log file.
	cat > "$m/System/Library/LaunchDaemons/com.a3xelte.sshd.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>Label</key>
	<string>com.a3xelte.sshd</string>
	<key>ProgramArguments</key>
	<array>
		<string>/bin/dash</string>
		<string>-c</string>
		<string>exec /usr/local/bin/dropbear -F -E -e -s -g -K 30 -r /private/etc/dropbear/dropbear_ed25519_host_key -r /private/etc/dropbear/dropbear_rsa_host_key -p 0.0.0.0:22 &gt;&gt; /private/var/log/dropbear.log 2&gt;&amp;1</string>
	</array>
	<key>UserName</key>
	<string>root</string>
	<key>RunAtLoad</key>
	<true/>
	<key>KeepAlive</key>
	<true/>
	<key>StandardOutPath</key>
	<string>/private/var/log/dropbear.log</string>
	<key>StandardErrorPath</key>
	<string>/private/var/log/dropbear.log</string>
	<key>EnvironmentVariables</key>
	<dict>
		<key>EDITOR</key>
		<string>nano</string>
		<key>TERM</key>
		<string>xterm-256color</string>
		<key>PATH</key>
		<string>/bin:/usr/bin:/usr/sbin:/usr/local/bin</string>
	</dict>
</dict>
</plist>
PLIST
	chmod 0644 "$m/System/Library/LaunchDaemons/com.a3xelte.sshd.plist"

	# Static-IP fallback job (RunAtLoad; the script waits for en0 then checks DHCP).
	cat > "$m/System/Library/LaunchDaemons/com.a3xelte.netfallback.plist" <<'PLIST'
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
	<key>Label</key>
	<string>com.a3xelte.netfallback</string>
	<key>ProgramArguments</key>
	<array>
		<string>/bin/sh</string>
		<string>/usr/local/bin/en0-fallback.sh</string>
	</array>
	<key>UserName</key>
	<string>root</string>
	<key>RunAtLoad</key>
	<true/>
	<key>KeepAlive</key>
	<false/>
	<key>StandardOutPath</key>
	<string>/private/var/log/netfallback.log</string>
	<key>StandardErrorPath</key>
	<string>/private/var/log/netfallback.log</string>
</dict>
</plist>
PLIST
	chmod 0644 "$m/System/Library/LaunchDaemons/com.a3xelte.netfallback.plist"

	# iOS launchd boots from the cached System/Library/xpc/launchd.plist; a
	# plist that is only added to LaunchDaemons/ is not scheduled (the cache
	# keys are the plist paths, the values the job dictionaries).
	if [[ -f $m/System/Library/xpc/launchd.plist ]]; then
		python3 -I - "$m/System/Library/xpc/launchd.plist" <<'PY'
import plistlib, sys
path = sys.argv[1]
with open(path, 'rb') as f:
    p = plistlib.load(f)
sshd = ['/bin/dash', '-c',
        'exec /usr/local/bin/dropbear -F -E -e -s -g -K 30 '
        '-r /private/etc/dropbear/dropbear_ed25519_host_key '
        '-r /private/etc/dropbear/dropbear_rsa_host_key '
        '-p 0.0.0.0:22 >> /private/var/log/dropbear.log 2>&1']
jobs = {
    '/System/Library/LaunchDaemons/com.a3xelte.sshd.plist': {
        'Label': 'com.a3xelte.sshd', 'ProgramArguments': sshd,
        'UserName': 'root', 'RunAtLoad': True, 'KeepAlive': True,
        'EnvironmentVariables': {'EDITOR': 'nano', 'TERM': 'xterm-256color',
                                 'PATH': '/bin:/usr/bin:/usr/sbin:/usr/local/bin'},
        'StandardOutPath': '/private/var/log/dropbear.log',
        'StandardErrorPath': '/private/var/log/dropbear.log',
    },
    '/System/Library/LaunchDaemons/com.a3xelte.netfallback.plist': {
        'Label': 'com.a3xelte.netfallback',
        'ProgramArguments': ['/bin/sh', '/usr/local/bin/en0-fallback.sh'],
        'UserName': 'root', 'RunAtLoad': True, 'KeepAlive': False,
        'StandardOutPath': '/private/var/log/netfallback.log',
        'StandardErrorPath': '/private/var/log/netfallback.log',
    },
}
p.setdefault('LaunchDaemons', {}).update(jobs)
with open(path, 'wb') as f:
    plistlib.dump(p, f, fmt=plistlib.FMT_BINARY)
print('added com.a3xelte.sshd and com.a3xelte.netfallback to the launchd cache')
PY
		chmod 0644 "$m/System/Library/xpc/launchd.plist"
	fi

	# UID/GID values are part of the iOS boot contract.
	chown -h 0:0 "$m/bin/dash" "$m/bin/sh" "$m"/bin/{ls,cp,mv,rm,cat,mkdir,chmod,ln,kill,killall,uname,launchctl} \
		"$m/usr/local/bin/dropbear" "$m/usr/local/bin/dropbearkey" \
		"$m"/private/etc/dropbear/*_host_key "$m/private/etc/shells" \
		"$m/private/etc/master.passwd" "$m/private/etc/passwd" \
		"$m/private/var/root/.ssh" "$m/private/var/root/.ssh/authorized_keys" \
		"$m/System/Library/LaunchDaemons/com.a3xelte.sshd.plist"
	[[ -f $m/System/Library/xpc/launchd.plist ]] && \
		chown -h 0:0 "$m/System/Library/xpc/launchd.plist"
	chmod 0700 "$m/private/var/root/.ssh"
	chmod 0600 "$m/private/var/root/.ssh/authorized_keys"
	for d in usr/bin usr/sbin usr/lib usr/libexec usr/share; do
		[[ -d $m/$d ]] && chown -R 0:0 "$m/$d"
	done
	chown -h 0:0 "$m/private/var/root/.profile" "$m/usr/local/bin/en0-fallback.sh" "$m/usr/bin/sbreload" \
		"$m/System/Library/LaunchDaemons/com.a3xelte.netfallback.plist"
	chmod 0644 "$m/private/var/root/.profile"
	chmod 0755 "$m/usr/local/bin/en0-fallback.sh"
	echo "ssh userland installed in $m"
	echo "  shell: $m/bin/sh -> $(readlink "$m/bin/sh")"
	echo "  daemon: $m/System/Library/LaunchDaemons/com.a3xelte.sshd.plist"
	echo "  root key: $(awk '{ print $1, substr($2, 1, 16) "..." }' "$m/private/var/root/.ssh/authorized_keys")"
}

if [[ -n $mnt ]]; then
	[[ -d $mnt/System/Library/LaunchDaemons ]] || { echo "$mnt is not an iOS root" >&2; exit 1; }
	install_into "$mnt"
	exit 0
fi

[[ $EUID == 0 ]] || { echo "run as root (or use --mnt on a mounted root)" >&2; exit 2; }
[[ -f $img ]] || { echo "no image $img" >&2; exit 1; }
owner=${SUDO_UID:-}
[[ -n $owner ]] && chown "$owner" "$img" || true
fsck.hfsplus -f -y "$img" | grep -v 'Illegal name' || true
mnt=$(mktemp -d)
trap 'mountpoint -q "$mnt" && umount "$mnt"; rmdir "$mnt"' EXIT
mount -t hfsplus -o loop,force "$img" "$mnt"
[[ -f $mnt/sbin/launchd ]] || { echo "no /sbin/launchd in $img" >&2; exit 1; }
install_into "$mnt"
sync
df -h "$mnt"
umount "$mnt"
fsck.hfsplus -f -y "$img" | grep -v 'Illegal name' || true
# Linux hfsplus updates only the primary volume header on unmount; XNU also
# reads the alternate copy 1024 bytes before the end.  Keep them identical.
python3 -I - "$img" <<'PY'
import os, sys
p = sys.argv[1]
n = os.path.getsize(p)
with open(p, 'r+b') as f:
    f.seek(1024)
    h = f.read(512)
    assert h[:2] in (b'H+', b'HX'), h[:2]
    f.seek(n - 1024)
    f.write(h)
PY
fsck_out=$(fsck.hfsplus -f -y "$img" || true)
echo "$fsck_out"
grep -q 'appears to be OK' <<<"$fsck_out" || { echo "fsck not clean" >&2; exit 1; }
[[ -n $owner ]] && chown "$owner" "$img"
sha256sum "$img"
