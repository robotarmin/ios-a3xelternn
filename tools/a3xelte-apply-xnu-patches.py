#!/usr/bin/env python3
"""a3xelte-apply-xnu-patches.py XNU_DIR SERIES_FILE [PRE_PATCH_DIR]

Apply the patches listed in SERIES_FILE (one path per line, relative to the
repository root; '#' comments) to XNU_DIR, in order. PRE_PATCH_DIR (blacktop's
darwin-xnu-build patches) is applied first exactly as blacktop does (strict
`git apply`, skip what does not apply: those target other macOS versions). The A5
series was written on a tree where blacktop's machine_routines.patch was already in.

blacktop's build.sh only tries strict `git apply` and silently skips failures.
The upstream ios-a5xelte series needs, per patch:
  * zero-context hunks: --unidiff-zero        (e.g. 0106-0108)
  * hand-edited hunk line counts: --recount   (0094, 0095)
  * an extra leading path component: -p2      (0122)
Stops at the first listed patch that applies in no variant (exit 1).
"""
import pathlib
import subprocess
import sys

VARIANTS = [[], ["--unidiff-zero"], ["--recount"], ["-p2"], ["-p2", "--unidiff-zero"], ["-p2", "--recount"]]


def apply(xnu, patch, variants):
    err = ""
    for v in variants:
        base = ["git", "apply", "--whitespace=nowarn", *v]
        r = subprocess.run(base + ["--check", str(patch)], cwd=xnu, capture_output=True, text=True)
        if r.returncode == 0:
            subprocess.run(base + [str(patch)], cwd=xnu, check=True)
            return True, " ".join(v) or "plain"
        if not v:  # the strict variant's error names the real mismatch
            errs = [l for l in r.stderr.splitlines() if l.startswith("error")]
            err = errs[0] if errs else (r.stderr.strip().splitlines() or [""])[-1]
    return False, err


def main(xnu, series, pre=None):
    xnu = pathlib.Path(xnu).resolve()
    series = pathlib.Path(series).resolve()
    if not series.is_file():
        sys.exit(f"{series}: not a series file")
    root = series.parent.parent  # SERIES_FILE lives in <repo>/xnu/
    if pre:
        for p in sorted(pathlib.Path(pre).resolve().glob("*.patch")):
            ok, _ = apply(xnu, p, [[]])
            print(f"pre   {'applied' if ok else 'skipped':16} {p.name}")
    n = 0
    for line in series.read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        p = root / line
        ok, how = apply(xnu, p, VARIANTS)
        if not ok:
            print(f"FAIL  {p.name}: {how}")
            print(f"stopped after {n} patches")
            sys.exit(1)
        n += 1
        print(f"ok    {how:16} {p.name}")
    print(f"all {n} patches applied")


if __name__ == "__main__":
    if len(sys.argv) not in (3, 4):
        sys.exit(__doc__)
    main(*sys.argv[1:])
