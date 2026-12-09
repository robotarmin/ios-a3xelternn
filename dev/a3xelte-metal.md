# A3 Metal port plan (owner request 2026-12-09: "metal is available, you have to make it")

No Mac needed: the iOS userland builds on GitHub macOS runners (Xcode iPhoneOS SDK),
workflow `.github/workflows/ios-userland.yml`; the kernel keeps building in `xnu.yml`.

## What exists
- A3 kernel already has the A5 GPU base: `0318` (A5 0125-0135 service, BUCK4, clocks) and
  `0320`/`0321`/`0323` (A5 0124, 0136-0146: full-frame Mali copy IOSurface -> DECON, 400 MHz).
  Works on hardware (boots 16-27).
- Donor A5 Metal stack (`dev/donor/A5XELTE_PROGRESS.md`, 2026-10-21 .. 11-03):
  kernel patches `xnu/patches/0147`-`0227` (private GPU UserClient, AS1 resource map, typed
  queue/fences, IOAcceleratorES proxy + Metal plugin discovery 0156/0157, installers 0159/0172/
  0183/0200, native render profiles 0177-0194, PosterBoard GPU client 0216/0222), userland
  `userland/a5mali-metal` (provider dylib `libA5MaliBridge.dylib`, `StockMetalPlugin`),
  `a5xelte-air-*` / `a5xelte-gpu-translation` (AIR -> SPIR-V -> Mali shader translation).
- A5 results: Metal device discoverable, QuartzCore shaders ran on Mali, best window 24.2 FPS at
  400 MHz (0253, retirement disabled); owner still reported similar UI speed; per-shader
  on-phone translation took minutes (metal2vulkan child), SpringBoard still SIGTRAPped.
  PosterBoard selectedLockPath trap was not fixed there either.

## Port stages (one CI run + one boot each)
1. CI: `ios-userland.yml` builds the provider unchanged (proves the toolchain path).
2. Kernel: rebase donor 0147-0158 onto the A3 series (720x1280, stride 2880, A3 Mali/PMU
   addresses already in 0318); opt-in boot-arg as on A5. Expect discovery log lines.
3. Installer: donor 0159/0172 embed the provider in the boot payload and install it to the
   USERDATA root at boot; A3 alternative = install from the PC with the block push tool
   (`tools/a3xelte-push-userdata.py`) - faster, fewer kernel changes.
4. Shader path: precompile the QuartzCore shader set on the CI runner (host translation, A5
   `a5xelte-air-translation`) instead of on the phone, ship the cache with the provider.
5. Native profiles / batching (donor 0177-0227) after first frames.

Claims stay separate: build success, discovery log, frames presented, owner-visible speed.
