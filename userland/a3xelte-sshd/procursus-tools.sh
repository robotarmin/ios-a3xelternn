#!/bin/bash
# procursus-tools.sh OUTROOT [WORKDIR]
#
# Populate OUTROOT with the Procursus rootful (iOS 14/1700) management tools
# and their dylibs: coreutils, grep/sed/find/tar, nano/less, plutil, uicache,
# sbreload, uidisplay, uishoot, mgask, nc, ifconfig/route/ping, ipconfig,
# sysctl, top, oslog, sftp-server, OpenSSH scp and xterm-256color.
#
# The phone's libSystem/dyld cache supplies the system libraries; every
# non-system dylib is copied into OUTROOT/usr/lib and signed later by
# build.sh.  Rootful packages are used (not /var/jb/rootless).
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
out=${1:?usage: $0 OUTROOT [WORKDIR]}
work=${2:-$(mktemp -d)}
mkdir -p "$out"/usr/bin "$out"/usr/sbin "$out"/usr/libexec \
	"$out"/usr/lib "$out"/usr/share/terminfo/x "$out"/usr/local/bin
mkdir -p "$work"/deb "$work"/boot

fetch() {  # fetch URL FILE
	[ -s "$2" ] || curl -fsSL --retry 3 --connect-timeout 30 -A 'a3xelte-ci/1' \
		-o "$2" "$1"
	[ -s "$2" ] || { echo "download failed: $1" >&2; exit 1; }
}

tar_zst() {  # archive dest
	if ! tar --zstd -xf "$1" -C "$2" 2>/dev/null; then
		tar -xf "$1" -C "$2"
	fi
}

extract_deb() {  # deb dest
	local deb=$1 dest=$2
	rm -rf "$dest"; mkdir -p "$dest"
	(cd "$dest" && ar x "$deb")
	(cd "$dest" && for f in data.tar.*; do
		case $f in
		*.zst) tar --zstd -xf "$f" 2>/dev/null || tar -xf "$f" ;;
		*.xz) xz -dc "$f" | tar -xf - ;;
		*.gz) tar -xzf "$f" ;;
		esac
	done)
}

while read -r name url; do
	case $name in ''|'#'*) continue ;; esac
	f=$work/$name
	fetch "$url" "$f"
	if [ "$name" = bootstrap ]; then
		rm -rf "$work/boot"; mkdir -p "$work/boot"
		tar_zst "$f" "$work/boot"
	else
		extract_deb "$f" "$work/deb/$name"
	fi
done < "$here/procursus-packages.txt"

copy() {  # source dest
	if [ -e "$1" ] || [ -L "$1" ]; then
		cp -a "$1" "$2"
	else
		echo "missing Procursus file: $1" >&2
		exit 1
	fi
}

# Core tools from the bootstrap (stock /bin/ps and /bin/df are already there).
for n in ls cp mv rm cat mkdir chmod chown ln kill killall uname grep sed find \
	tar du sleep; do
	copy "$work/boot/usr/bin/$n" "$out/usr/bin/$n"
done

# Extra tools.
copy "$work/deb/plutil/usr/bin/plutil" "$out/usr/bin/plutil"
copy "$work/deb/netcat/usr/bin/nc" "$out/usr/bin/nc"
copy "$work/deb/netcat/usr/bin/netcat" "$out/usr/bin/netcat"
for n in uicache sbreload mgask uiopen; do
	copy "$work/deb/uikittools/usr/bin/$n" "$out/usr/bin/$n"
done
for n in uidisplay uishoot; do
	copy "$work/deb/uikittools-extra/usr/bin/$n" "$out/usr/bin/$n"
done
copy "$(find "$work/deb/firmware-sbin" -name ipconfig -type f | head -1)" \
	"$out/usr/sbin/ipconfig"
copy "$work/deb/system-cmds/usr/sbin/sysctl" "$out/usr/sbin/sysctl"
for n in ifconfig route ping ping6 netstat arp traceroute; do
	copy "$work/deb/network-cmds/usr/sbin/$n" "$out/usr/sbin/$n"
done
copy "$work/deb/top/usr/bin/top" "$out/usr/bin/top"
copy "$work/deb/oslog/usr/bin/oslog" "$out/usr/bin/oslog"
copy "$work/deb/openssh-sftp-server/usr/libexec/sftp-server" "$out/usr/libexec/sftp-server"
copy "$work/deb/openssh-client/usr/bin/scp" "$out/usr/bin/scp"
copy "$work/deb/openssh-client/usr/bin/sftp" "$out/usr/bin/sftp"
for n in nano rnano; do
	[ -e "$work/deb/nano/usr/bin/$n" ] && copy "$work/deb/nano/usr/bin/$n" "$out/usr/bin/$n"
done
for n in less lesskey lessecho more; do
	[ -e "$work/deb/less/usr/bin/$n" ] && copy "$work/deb/less/usr/bin/$n" "$out/usr/bin/$n"
done

# Resolve only the non-system dylibs the tools actually use.  The sources are
# the bootstrap and the extra debs; /System/Library and libSystem are system.
queue=$(mktemp)
for d in "$out/usr/bin" "$out/usr/sbin" "$out/usr/libexec"; do
	find "$d" -maxdepth 1 -type f ! -name '*.sh' >> "$queue"
done
while IFS= read -r f; do
	for dep in $(otool -L "$f" 2>/dev/null | tail -n +2 | awk '{print $1}'); do
		case $dep in
		/usr/lib/libSystem.B.dylib|/System/Library/*) continue ;;
		/usr/lib/*) name=${dep#/usr/lib/} ;;
		*) continue ;;
		esac
		[ -e "$out/usr/lib/$name" ] && continue
		for src in "$work/boot/usr/lib/$name" "$work"/deb/*/usr/lib/$name; do
			[ -e "$src" ] || continue
			cp -a "$src" "$out/usr/lib/"
			echo "$out/usr/lib/$name" >> "$queue"
			break
		done
	done
done < "$queue"
rm -f "$queue"

# Convenience names.
ln -sfn uiopen "$out/usr/bin/open"
ln -sfn nano "$out/usr/bin/vi"

# xterm-256color for nano/less/top.
copy "$work/boot/usr/share/terminfo/x/xterm-256color" \
	"$out/usr/share/terminfo/x/xterm-256color"
chmod 0755 "$out"/usr/bin/* "$out"/usr/sbin/* "$out"/usr/libexec/* 2>/dev/null || true
chmod 0644 "$out/usr/share/terminfo/x/xterm-256color"
echo "procursus tools staged in $out"
