#!/usr/bin/env bash
# Re-create ref/ (gitignored) at the exact commits docs/a3xelte-hardware.md cites.
# Read-only on the network: it only clones public repositories.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p ref

clone_at() {  # <dir> <url> <branch-or-tag> <expected-commit>
  local dir=$1 url=$2 ref=$3 want=$4
  if [ ! -d "ref/$dir/.git" ]; then
    git clone --depth 1 --branch "$ref" "$url" "ref/$dir"
  fi
  local have
  have=$(git -C "ref/$dir" rev-parse HEAD)
  if [ -n "$want" ] && [ "$have" != "$want" ]; then
    echo "WARNING: ref/$dir is at $have, docs cite $want." >&2
    echo "         Line numbers in docs/a3xelte-hardware.md may be off." >&2
  else
    echo "ref/$dir OK at $have"
  fi
}

clone_at kernel   https://github.com/LineageOS/android_kernel_samsung_universal7580        lineage-18.1 2a746c1bc1a41eae05988c153f527c8a5dc72d07
clone_at device   https://github.com/LineageOS/android_device_samsung_a3xelte              lineage-18.1 6a9c9cfad6e09127a07faba24916ee0de228263c
clone_at common   https://github.com/LineageOS/android_device_samsung_universal7580-common lineage-18.1 1a9704712d8c7f9938ada30da91e5287af1bfa8d
clone_at hwsamsung https://github.com/LineageOS/android_hardware_samsung                   lineage-18.1 6710479da9e205360dc9097a7aa264bb40e6e5be

# Needed from M2 on (not cloned by default; large):
#   git clone --depth 1 --branch xnu-4903.270.47 https://github.com/apple-oss-distributions/xnu ref/xnu
#     (tag object f746d834..., commit 494ffe1c29d37ca720c37328feb83069c9641b67)
#   git clone --depth 1 https://github.com/Maziek123/ios-xnu-combo ref/ios-xnu-combo
#   git clone --depth 1 https://github.com/devilAPI/ios3ds ref/ios3ds
