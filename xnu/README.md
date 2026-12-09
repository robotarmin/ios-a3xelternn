# Kernel

The kernel is XNU 8796, built by the [xnu workflow](../.github/workflows/xnu.yml) on GitHub's macOS runners.

- Patches: `patches/` (inherited from ios-sweet and ios-a5xelte) and `a3xelte/` (this phone).
- Order: [a3xelte-series.txt](a3xelte-series.txt), applied by `tools/a3xelte-apply-xnu-patches.py`.
- Build: `gh workflow run xnu.yml --ref a3xelte`, then download the `xnu-kernel` artifact.
