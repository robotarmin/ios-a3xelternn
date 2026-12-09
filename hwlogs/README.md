# hwlogs/

Logs captured **on the real phone** by its owner. This folder is the only evidence that can
move an area to `works on hardware` in dev/STATUS.md.

Naming: `m<milestone>-<what>-<YYYYMMDD-HHMMSS>.<ext>`, e.g. `m1-uart-shim-20261210-141500.log`.
Never put partition images or Apple/Samsung binaries here (blocked by .gitignore).
Check for identifiers (serial numbers, IMEI) before pushing anywhere public.
Every capture is masked with `tools/a3xelte-scrub-ids.py DIR` (adb connected) or
`--offline` (uses the device tree's `/chosen/serial`). RAM-recovered logs such as
`last_kmsg` contain bit-flipped copies of identifier lines, so the tool also matches
field names and known values with a few flipped characters.
