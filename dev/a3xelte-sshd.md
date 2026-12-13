# SSH on the iOS root (A3XELTE)

The stock iOS 16.7.16 root image has no SSH server **and no shell at all**:
`out/a4/ios-root.img` has only `/bin/df`, `/bin/ps`, 23 binaries in
`/usr/bin`, 31 in `/usr/sbin`, and no `sh`, `bash`, `dash`, `busybox`,
`sshd` or `dropbear` anywhere (checked with an HFS+ catalog reader).  The
`_sshd` uid in `/etc/passwd` is a leftover; there is no
`com.openssh.sshd.plist`.

So SSH is bring-your-own-userland.  Two halves:

| Half | Where | What |
|---|---|---|
| Build | `.github/workflows/sshd.yml` -> `userland/a3xelte-sshd/build.sh` | dropbear, dropbearkey, dash, 11 minimal tools, launchctl, host keys; signed 4 KiB |
| Install | `tools/a3xelte-ios-sshd-inject.sh` | writes the staging tree, root key, passwd shell, launchd job into the HFS+ image |

## Build (macOS runner, iPhoneOS SDK)

`build.sh OUTDIR` uses exactly:

```
SDK=$(xcrun --sdk iphoneos --show-sdk-path)
CC="xcrun --sdk iphoneos clang"
CFLAGS="-arch arm64 -target arm64-apple-ios16.0 -isysroot $SDK -Os"
LDFLAGS="-arch arm64 -target arm64-apple-ios16.0 -isysroot $SDK -Wl,-segalign,0x1000"
```

- **dropbear 2024.86** (`--disable-zlib --disable-pam --disable-utmp
  --disable-utmpx --disable-wtmp --disable-wtmpx --disable-lastlog
  --disable-loginfunc --disable-pututline --disable-pututxline`, plus
  `--disable-openpty`): `localoptions.h` keeps pubkey auth, drops password
  auth, sets `DEFAULT_PATH`, and defines `USE_DEV_PTMX 1` — configure skips
  its `/dev/ptmx` file check when cross-compiling, and the legacy
  `/dev/ptyp0..8` nodes on this devfs fail with EAGAIN (`ptytest`).  The
  `/dev/ptmx` path uses libSystem `grantpt`/`unlockpt`/`ptsname` and opens
  `/dev/ttys000`, so the binary does not pull in `libutil`; the
  libSystem-only check stays true.  Only `dropbear` and `dropbearkey` are
  built (`PROGRAMS=`).  A one-line backport of thingino PR #1821
  (`channel->bidir_fd = 1` for the pty master) keeps a client EOF from
  closing the pty master before the child opens the slave; without it
  `ssh -tt host cmd` from a non-tty client hangs.
- **dash 0.5.12** (Debian orig tarball; the author's host was unreachable):
  `--host=aarch64-apple-darwin`, with `ac_cv_func_strchrnul=no` because the
  phone's 20H392 libSystem has no `strchrnul` (dash's own fallback is used).
- **minutils**: `userland/a3xelte-sshd/minutils.c`, one small C file compiled
  per tool (`-DTOOL_LS` ...) for `ls cp mv rm cat mkdir chmod ln kill
  killall uname`.  `killall` uses `sysctl(KERN_PROC_ALL)` because XNU has no
  procfs.  This avoids the Procursus `.deb` builds, which depend on
  `libiosexec`/`libpam` and would fail the libSystem-only check.
  `ptytest.c` is a diagnostic built into the artifact but never installed.
- **launchctl**: the one prebuilt binary, from the rootful Procursus
  `binpacks/1700/binpack-iphoneos-arm64.tar` (sha256 pinned).  Its
  `launchctl` is arm64 platform 2 and links **only** libSystem.  The
  `launchctl` `.deb` is the rootless build and pulls `libiosexec`.
- **host keys**: a native dropbearkey built from the same tarball generates
  `dropbear_ed25519_host_key` and `dropbear_rsa_host_key` once, in CI, so the
  phone never waits on entropy at first boot.

`verify_macho.py` fails the build unless each binary is an arm64
`MH_EXECUTE`, declares iOS/`minos` (16.0 for our sources, 14.0 for the
prebuilt launchctl), links only `/usr/lib/libSystem.B.dylib`, has 4 KiB
segment/section layout (`-Wl,-segalign,0x1000`), and carries a code
signature with `pageSize = 2**12` (`codesign --pagesize 4096`).

## Install

```
# artifact `a3xelte-sshd` from the sshd workflow, extracted
sudo tools/a3xelte-ios-sshd-inject.sh out/a4/userdata-boot27.img \
     /path/to/a3xelte-sshd ~/.ssh/id_ed25519.pub
```

`tools/a3xelte-a4-root.sh` calls the same installer when
`A3_SSHD_STAGE` (artifact dir) and `A3_SSHD_PUBKEY` are set, so a fresh
`mkiosroot.sh` root can carry SSH from the start.  `A3_SSHD_HOSTKEYS=DIR`
seeds a fresh image with an existing host key pair (the injector otherwise
uses the artifact's keys; keys already in the image are always kept).

What it writes:

```
/bin/dash                    0755 0:0      (dash)
/bin/sh -> dash              symlink
/bin/{ls,cp,mv,rm,cat,mkdir,chmod,ln,kill,killall,uname,launchctl}  0755 0:0
/usr/local/bin/{dropbear,dropbearkey}                               0755 0:0
/private/etc/dropbear/dropbear_{ed25519,rsa}_host_key              0600 0:0
/private/var/root/.ssh/authorized_keys                             0600 0:0
/private/etc/master.passwd + passwd: root ...:/var/root:/bin/sh
/private/etc/shells: /bin/sh, /bin/dash
/System/Library/LaunchDaemons/com.a3xelte.sshd.plist               0644 0:0
/System/Library/xpc/launchd.plist: + com.a3xelte.sshd job (the cached
                                    launchd job table launchd boots from)
```

The job runs, through `/bin/dash -c`, `exec /usr/local/bin/dropbear -F -E
-r <ed25519> -r <rsa> -p 0.0.0.0:22 >> /private/var/log/dropbear.log 2>&1`
as root.  `0.0.0.0` makes the bind explicitly IPv4: over plain `-p 22`
dropbear uses `getaddrinfo(NULL, "22", AI_PASSIVE)`, and on this early-boot
userland the resolver blocked until the network was up (~3 min; the pid file
was written at 22:43 for a 22:40 boot) and the process never answered on
IPv4.  The shell redirect also keeps dropbear's stderr in the log even if
launchd's `StandardErrorPath` does not take effect.  `-s`/`-g` are not
passed: dropbear 2024.86 only compiles those options in when password auth
is enabled, and it is compiled out.

## Access

- **Wi-Fi (en0)**: after the link is up, `ssh root@<phone-ip>` (DHCP works on
  open networks; on WPA2 the 537 pairwise-key fix is the path).  Static IPv4
  also works.
- **USB CDC-ECM**: not a TCP transport yet.  The live-log link is raw frames
  from 192.168.7.2 with no ifnet; SSH over USB would need an ifnet first.

Only key auth is enabled (`DROPBEAR_SVR_PASSWORD_AUTH 0`), so the host does
not expose the legacy root password hash in `/etc/passwd`.

Host keys are the phone's identity: the inject script keeps the keys already
in the image, so re-injecting a rebuilt userland does not invalidate
`known_hosts`.

## State

- **Works on hardware (2026-12-13): exec and interactive login.**  The
  first report was based on `ssh root@192.168.0.37 'cmd'` (exec) only, which
  was premature; interactive login then failed with `PTY allocation request
  failed`.  After the pty fixes the login shell works:
  `# SHELL_OK`, `Darwin iPhone 22.6.0 ... iPad8,6`, prompt returned, and
  `ssh -tt root@... 'echo PTY_OK; /bin/uname -a'` works from a non-tty
  client too.  Final CI run 49172007722; `verify_macho.py` passed on the
  binaries and `tools/a3xelte-ios-symbol-audit.py` reported 254 undefined
  symbols, 0 missing from the phone's 20H392 dyld cache.
- SSH comes up ~3-4 min after boot (the early-boot `getaddrinfo` block); the
  launchd job is in both the plist and the `xpc/launchd.plist` cache.
- Only the listed tools are shipped: `/bin/head`, `/usr/bin/ssh` etc. are
  not on the image.
- USB CDC-ECM is still not a TCP transport (raw frames, no ifnet); Wi-Fi
  `en0` is the SSH path.
