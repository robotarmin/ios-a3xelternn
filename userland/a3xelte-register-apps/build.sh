#!/bin/sh
# Build and ad-hoc sign the helper (macOS with the iPhoneOS SDK; see .github/workflows/ios-helper.yml).
# 4 KiB CodeDirectory pages: XNU on these phones validates the Mach-O header from a 4 KiB
# allocation and loses CS_VALID with 16 KiB pages (A5 donor 0162).
set -eu
src=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
out=${1:?output directory}
mkdir -p "$out"
xcrun --sdk iphoneos clang -target arm64-apple-ios16.0 -mcpu=cortex-a53 -march=armv8-a+crypto \
    -fobjc-arc -fblocks -Wall -Wextra -Werror -Os \
    "$src/A3RegisterApps.m" -framework Foundation -o "$out/a3xelte-register-apps"
codesign --force --sign - --pagesize 4096 --identifier com.a3xelte.register-apps \
    --entitlements "$src/entitlements.plist" "$out/a3xelte-register-apps"
codesign --verify --strict "$out/a3xelte-register-apps"
codesign -d --entitlements - "$out/a3xelte-register-apps"
otool -l "$out/a3xelte-register-apps" | grep -A4 LC_BUILD_VERSION
shasum -a 256 "$out/a3xelte-register-apps"
