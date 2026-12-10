#!/bin/sh
# ci-tools.sh TOOL... - provide build tools on GitHub macOS runners without Homebrew.
#
# Homebrew no longer ships bottles for Intel macOS, so any brew install that touches a
# dependency compiles it from source (xnu run 48561831037 spent its whole Deps step building
# libunistring for bash). Everything here goes into ~/.a3tools, which the workflows keep in
# the Actions cache (key: hash of this file), so a warm run only checks that the files exist.
#
# Tools: bash (5.x, GNU source), bison (GNU source), ninja cmake meson mako pyyaml packaging
# (Python wheels in a private venv), jq (preinstalled on the images; checked only).
# Adds ~/.a3tools/bin and the venv to GITHUB_PATH when run inside Actions.
set -eu
T="$HOME/.a3tools"
BASH_V=5.3
BISON_V=3.8.2
GNU=https://ftpmirror.gnu.org
mkdir -p "$T/bin" "$T/src"
jobs=$(sysctl -n hw.ncpu 2>/dev/null || nproc)

gnu_build() { # name version extra-configure-args...
    n=$1 v=$2; shift 2
    [ -x "$T/bin/$n" ] && return 0
    echo "ci-tools: building $n $v from source"
    (cd "$T/src" && curl -fsSL --retry 3 "$GNU/$n/$n-$v.tar.gz" | tar xz &&
     cd "$n-$v" && ./configure -q --prefix="$T" "$@" >/dev/null &&
     make -s -j"$jobs" >/dev/null && make -s install >/dev/null)
    rm -rf "$T/src/$n-$v"
}

venv_pkgs=""
for tool in "$@"; do
    case $tool in
    bash) gnu_build bash "$BASH_V" --without-bash-malloc --disable-nls ;;
    bison) gnu_build bison "$BISON_V" --disable-nls ;;
    ninja | cmake | meson | mako | pyyaml | packaging) venv_pkgs="$venv_pkgs $tool" ;;
    jq) command -v jq >/dev/null || { echo "ci-tools: jq missing from the image" >&2; exit 1; } ;;
    *) echo "ci-tools: unknown tool $tool" >&2; exit 2 ;;
    esac
done

if [ -n "$venv_pkgs" ]; then
    # a cached venv breaks if the image moved its Python; recreate it then
    "$T/venv/bin/python3" -c "" 2>/dev/null || { rm -rf "$T/venv"; python3 -m venv "$T/venv"; }
    missing=""
    for p in $venv_pkgs; do
        "$T/venv/bin/python3" -m pip show -q "$p" >/dev/null 2>&1 || missing="$missing $p"
    done
    # shellcheck disable=SC2086
    [ -z "$missing" ] || "$T/venv/bin/python3" -m pip install -q --disable-pip-version-check $missing
fi

if [ -n "${GITHUB_PATH:-}" ]; then
    echo "$T/bin" >> "$GITHUB_PATH"
    [ -z "$venv_pkgs" ] || echo "$T/venv/bin" >> "$GITHUB_PATH"
fi
PATH="$T/bin:$T/venv/bin:$PATH"
for tool in "$@"; do
    case $tool in mako | pyyaml | packaging) continue ;; esac
    printf '%s: %s (%s)\n' "$tool" "$(command -v "$tool")" "$("$tool" --version 2>&1 | head -1)"
done
