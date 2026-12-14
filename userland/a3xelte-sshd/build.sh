#!/bin/bash
# Build the A3XELTE iOS SSH userland on a macOS runner (iPhoneOS SDK required):
#
#   userland/a3xelte-sshd/build.sh OUTDIR
#
# OUTDIR is a staging tree that mirrors the iOS root:
#   bin/{dash,ls,cp,mv,rm,cat,mkdir,chmod,ln,kill,killall,uname,launchctl}
#   usr/local/bin/{dropbear,dropbearkey}
#   private/etc/dropbear/dropbear_{ed25519,rsa}_host_key   (generated here)
#
# Only libSystem.B.dylib may be linked; every binary is built with
# -Wl,-segalign,0x1000 and signed with `codesign --pagesize 4096` so it runs
# in the port's 4 KiB-page iOS 16 userland.  See dev/a3xelte-sshd.md.
set -euo pipefail

here=$(cd "$(dirname "$0")" && pwd)
out=${1:?usage: $0 OUTDIR}
work=${WORKDIR:-$(mktemp -d)}
mkdir -p "$out"/bin "$out"/usr/local/bin "$out"/private/etc/dropbear

DROPBEAR_VER=2024.86
DROPBEAR_SHA=e78936dffc395f2e0db099321d6be659190966b99712b55c530dd0a1822e0a5e
DASH_VER=0.5.12
DASH_SHA=6a474ac46e8b0b32916c4c60df694c82058d3297d8b385b74508030ca4a8f28a
# Procursus ios-arm64 binpack (rootful, iOS 16 era): take launchctl, which links
# only libSystem.  The launchctl .deb is the rootless build and pulls libiosexec.
BINPACK_SHA=46a0a5185bd7dfcca7c5d022b1cb82325dcdf42d86c243e0c17f55e15c3e54bd
BINPACK_URL=https://apt.procurs.us/binpacks/1700/binpack-iphoneos-arm64.tar

SDK=$(xcrun --sdk iphoneos --show-sdk-path)
CLANG=$(xcrun --sdk iphoneos -f clang)
XCRUN="xcrun --sdk iphoneos"
CFLAGS="-arch arm64 -target arm64-apple-ios16.0 -isysroot $SDK -Os"
LDFLAGS="-arch arm64 -target arm64-apple-ios16.0 -isysroot $SDK -Wl,-segalign,0x1000"

echo "SDK: $SDK"
echo "CC:  $CLANG"
echo "work: $work"

fetch() {  # fetch URL SHA FILE
	[ -s "$3" ] || curl -fsSL --retry 3 -o "$3" "$1"
	echo "$2  $3" | shasum -a 256 -c - >/dev/null
}

# ---------------------------------------------------------------- dropbear ---
fetch "https://matt.ucc.asn.au/dropbear/releases/dropbear-$DROPBEAR_VER.tar.bz2" \
	"$DROPBEAR_SHA" "$work/dropbear.tar.bz2"
rm -rf "$work/dropbear-$DROPBEAR_VER"
tar -xjf "$work/dropbear.tar.bz2" -C "$work"
cd "$work/dropbear-$DROPBEAR_VER"
# A client EOF must not close the pty master before the child opens the slave
# (thingino PR #1821); without this `ssh -tt host cmd` from a non-tty hangs.
patch -p1 < "$here/dropbear-pty-bidir.patch"
cat > localoptions.h <<'EOF'
/* A3XELTE iOS: key-only root logins; the image ships dash as /bin/sh. */
#define DROPBEAR_SVR_PUBKEY_AUTH 1
#define DROPBEAR_SVR_PASSWORD_AUTH 1   /* -s -g in the plist disable it again */
#define DEFAULT_PATH "/bin:/usr/bin:/usr/sbin:/usr/local/bin"
/* Configure skips the /dev/ptmx file check when cross compiling, which left
 * dropbear on the legacy /dev/ptyXX path (EAGAIN on this devfs).  The iOS
 * /dev/ptmx opens; use grantpt/unlockpt/ptsname from libSystem. */
#define USE_DEV_PTMX 1
EOF
CC="$CLANG" CFLAGS="$CFLAGS" LDFLAGS="$LDFLAGS" CPP="$CLANG -E $CFLAGS" \
ac_cv_type_uid_t=yes ac_cv_type_mode_t=yes ac_cv_type_pid_t=yes \
ac_cv_type_size_t=yes ac_cv_type_uint8_t=yes ac_cv_type_u_int8_t=yes \
ac_cv_type_uint16_t=yes ac_cv_type_u_int16_t=yes ac_cv_type_uint32_t=yes \
ac_cv_type_u_int32_t=yes ac_cv_type_struct_sockaddr_storage=yes \
ac_cv_type_socklen_t=yes ./configure \
	--host=aarch64-apple-darwin \
	--disable-zlib --disable-pam \
	--disable-utmp --disable-utmpx --disable-wtmp --disable-wtmpx \
	--disable-lastlog --disable-loginfunc --disable-pututline \
	--disable-pututxline --disable-openpty || {
		echo "--- configure failed; config.log around uid_t/socklen ---" >&2
		grep -n -B3 -A25 -E 'uid_t|socklen_t' config.log | head -160 >&2
		exit 1
	}
make -j"$(sysctl -n hw.ncpu)" PROGRAMS="dropbear dropbearkey scp"
install -m 0755 dropbear "$out/usr/local/bin/dropbear"
install -m 0755 dropbearkey "$out/usr/local/bin/dropbearkey"
install -m 0755 scp "$out/usr/local/bin/dropbear-scp"
# The injector uses these flags only with this (password-auth-compiled) dropbear.
printf '%s\n' '-e -s -g -K 30' > "$out/sshd-flags"

# Host keys are generated once, offline, by a native build of dropbearkey so
# the phone never blocks on entropy during the first boot (no shell there).
rm -rf "$work/dropbear-native"
mkdir -p "$work/dropbear-native"
tar -xjf "$work/dropbear.tar.bz2" -C "$work/dropbear-native" --strip-components=1
cd "$work/dropbear-native"
./configure --disable-zlib --disable-pam \
	--disable-utmp --disable-utmpx --disable-wtmp --disable-wtmpx \
	--disable-lastlog --disable-loginfunc --disable-pututline \
	--disable-pututxline --disable-openpty >/dev/null
make -j"$(sysctl -n hw.ncpu)" dropbearkey >/dev/null
./dropbearkey -t ed25519 -f "$out/private/etc/dropbear/dropbear_ed25519_host_key"
./dropbearkey -t rsa -s 2048 -f "$out/private/etc/dropbear/dropbear_rsa_host_key"
chmod 0600 "$out"/private/etc/dropbear/*_host_key

# -------------------------------------------------------------------- dash ---
fetch "https://deb.debian.org/debian/pool/main/d/dash/dash_$DASH_VER.orig.tar.gz" \
	"$DASH_SHA" "$work/dash.tar.gz"
rm -rf "$work/dash-$DASH_VER"
tar -xzf "$work/dash.tar.gz" -C "$work"
cd "$work/dash-$DASH_VER"
CC="$CLANG" CFLAGS="$CFLAGS" LDFLAGS="$LDFLAGS" \
	ac_cv_func_strchrnul=no ac_cv_func_mempcpy=no \
	./configure --host=aarch64-apple-darwin
make -j"$(sysctl -n hw.ncpu)"
install -m 0755 src/dash "$out/bin/dash"

# ------------------------------------------------------------- minutils ------
# ls cp mv rm cat mkdir chmod ln kill killall uname, one C file compiled per
# tool.  These are replacements for the tools the iOS 16 root does not ship.
for tool in ls cp mv rm cat mkdir chmod ln kill killall uname; do
	upper=$(echo "$tool" | tr '[:lower:]' '[:upper:]')
	echo "cc $tool"
	"$CLANG" $CFLAGS -Wall -Wextra -Wno-unused-function \
		-DTOOL_"$upper" "$here/minutils.c" -o "$out/bin/$tool" $LDFLAGS
done

# Procursus rootful tools and dylibs into the same staging root.
echo "== Procursus tools"
bash "$here/procursus-tools.sh" "$out" "$work/procursus"

# Diagnostic only: built into the artifact, never installed in the image.
"$CLANG" $CFLAGS -Wall -Wextra "$here/ptytest.c" -o "$out/bin/ptytest" $LDFLAGS
"$CLANG" $CFLAGS -Wall -Wextra "$here/axprobe.c" -o "$out/bin/axprobe" $LDFLAGS
"$CLANG" $CFLAGS -Wall -Wextra "$here/axset.c" -o "$out/bin/axset" $LDFLAGS

# ------------------------------------------------------------ launchctl ------
# Procursus rootful binpack: launchctl is arm64 iOS platform 2, links only
# /usr/lib/libSystem.B.dylib (checked below).
fetch "$BINPACK_URL" "$BINPACK_SHA" "$work/binpack.tar"
rm -rf "$work/binpack"
mkdir -p "$work/binpack"
tar -xf "$work/binpack.tar" -C "$work/binpack" 2>/dev/null
install -m 0755 "$work/binpack/bin/launchctl" "$out/bin/launchctl"

# ------------------------------------------------------- verify and sign -----
sign() {
	local f=$1 name
	name=$(basename "$f")
	echo "sign $f"
	codesign --force --sign - --pagesize 4096 \
		--identifier "com.a3xelte.sshd.$name" "$f"
	codesign --verify --strict "$f"
	# launchctl is the prebuilt Procursus binpack binary (minos 14.0); the
	# sources we build here are all arm64-apple-ios16.0.
	if [ "$name" = launchctl ]; then
		python3 "$here/verify_macho.py" --min-os 14.0 "$f"
	else
		python3 "$here/verify_macho.py" "$f"
	fi
}

for f in "$out"/bin/* "$out"/usr/local/bin/*; do
	sign "$f"
done

# Procursus management tools (coreutils, nano/less, plutil, uicache, network
# tools, sftp-server, ...).  They may link system frameworks, so allow those;
# every non-system dylib is bundled in $out/usr/lib.
sign_tool() {
	local f=$1 name
	name=$(basename "$f")
	file "$f" | grep -q 'Mach-O' || return 0
	echo "sign tool $f"
	codesign --force --sign - --pagesize 4096 \
		--identifier "com.a3xelte.tools.$name" "$f"
	codesign --verify --strict "$f"
	python3 "$here/verify_macho.py" --allow-system --stage-lib "$out/usr/lib" \
		--min-os 14.0 "$f"
}
for d in "$out/usr/bin" "$out/usr/sbin" "$out/usr/libexec"; do
	[ -d "$d" ] || continue
	for f in "$d"/*; do
		[ -L "$f" ] && continue
		sign_tool "$f"
	done
done
for f in "$out"/usr/lib/*.dylib; do
	[ -e "$f" ] || continue
	[ -L "$f" ] && continue
	sign_tool "$f"
done

# ---------------------------------------------------------------- manifest ---
# Optional: check every undefined symbol against the phone's own dyld cache
# (the CI SDK is newer than the 20H392 userland; see the script's docstring).
if [ -n "${A3XELTE_DYLD_CACHE:-}" ]; then
	python3 "$here/../../tools/a3xelte-ios-symbol-audit.py" \
		"$A3XELTE_DYLD_CACHE" "$out"/bin/* "$out"/usr/local/bin/*
fi
(
	cd "$out"
	find . -type f -print0 | sort -z | xargs -0 shasum -a 256
) > "$out/MANIFEST.sha256"
echo "--- manifest ---"
cat "$out/MANIFEST.sha256"
echo "--- alignments ---"
for f in "$out"/bin/* "$out"/usr/local/bin/*; do
	printf '%-40s ' "${f#"$out"/}"
	otool -l "$f" | grep ' align ' | sort -u | tr '\n' ' '
	echo
done
echo "build ok: $out"
