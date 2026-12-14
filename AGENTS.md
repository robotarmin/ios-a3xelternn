# Working on the A5XELTE fork

- This repo is the SM-A310F (a3xelte) port, one branch: `main`. `README.md` is the only user-facing document; keep it short. Developer notes live in `dev/`: `dev/STATUS.md` is the active handoff (update it after each milestone), `dev/a3xelte-*.md` the A3 plans; donor history (A5, SWEET) is in `dev/donor/`.

- For Samsung SM-A510F work, read `dev/donor/A5XELTE_PROGRESS.md` and `dev/donor/a5xelte-migration-map.md` first. Record new device evidence in the former and commit completed changes. Keep private VM addresses, passwords, device dumps and downloaded Apple binaries out of git.
- Preserve recovery p11, EFS p3 and the existing Linux BOOT checkpoint. Current XNU trials may write only the explicitly authorized BOOT p10; the donor's Xiaomi `fastboot` and USERDATA instructions are not A5XELTE instructions.
- Keep build success, recovered kernel markers, physical screen reports and iOS runtime behavior as separate claims. `dev/donor/NOTES.md` below is SWEET donor history; do not edit it to imply Samsung behavior.
- **Never stop between arming the USB capture and rebooting the phone.** Starting `tools/a3xelte-usblog.sh` is not a milestone: the same step must write BOOT p10 (when a new image is ready) and run `adb reboot`, otherwise the capture waits and the boot never happens. Do not "plan to reboot later" — flash and reboot in the same action.

## Original SWEET contributor instructions (donor reference)

- Read `dev/donor/NOTES.md` before starting; it contains the project goal, hardware facts,
  current blocker, local artifact locations and the next concrete action.
- The user switches agents frequently. Update the active handoff in `dev/donor/NOTES.md`
  after each milestone and before stopping. Record commits, CI run IDs, exact
  build/boot results and unfinished work. Distinguish observations from guesses.
- Commit completed changes. Use `gh` for GitHub Actions kernel builds and logs.
  Local single-file cross-compiles are useful before spending a CI run.
- Device bring-up uses temporary `fastboot boot` images. Preserve the Android
  installation and partition backups. The user approved (2026-10-15) using
  internal UFS for iOS and said Android may be deleted: the iOS root goes
  into the existing `userdata` partition (no GPT changes). Keep bootloaders,
  recovery, modem, persist and the backups intact, and confirm each
  destructive step with the user before running it.
- Keep device dumps, serial numbers and downloaded Apple artifacts out of git.
