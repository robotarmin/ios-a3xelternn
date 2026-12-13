# Disabled iOS services (A3XELTE speed pass)

The iOS 16.7.16 root boots 512 launchd jobs. Many serve hardware or online
features this port does not have (baseband, camera, GPS, Apple ID, a second
Apple device) and some were crash-looping (Siri TTS, `assetsd`, Notes widget).
On 2026-12-13, 90 of them were disabled with:

```
tools/a3xelte-ios-services.sh disable          # root@192.168.0.37
# reboot
```

Mechanism: `launchctl disable system/<label>` writes the label to
`/private/var/db/com.apple.xpc.launchd/disabled.plist` on USERDATA.  The
boot cache (`/System/Library/xpc/launchd.plist`) is not edited; launchd
honours the disabled list when it imports the jobs at boot.  Running jobs
are not unloaded by `disable` — they keep running until the reboot (killing
them just makes KeepAlive start them again).

The exact labels are in `tools/a3xelte-ios-disabled-services.txt`; undo with
`tools/a3xelte-ios-services.sh enable` and a reboot.

## Result (boot 58 kernel, 2026-12-13)

- SSH came back after the reboot; none of the 90 labels appears with a PID in
  `launchctl list` (419 lines, was 512); `launchctl print-disabled system`
  shows 92 disabled (the 90 + the stock `dhcp6d`/`bootpd`).
- `ps` after boot: `backboardd` ~35 %, SpringBoard ~7 %, `wifid` ~4 % (the
  SSH session itself was 30-40 % during the handshake).  The UI/compositor
  is the remaining cost, so this pass removes background crash loops/heat,
  not the frame-rate bottleneck.
- The Siri TTS/`assetsd`/Notes-widget crash sources are among the disabled
  jobs (Siri/assistant, `assetsd`, `chronod`); the crash reporter
  (`ReportCrash`, `DumpPanic`, `crash_mover`) was kept.

## What no longer works

- **Widgets** (`chronod`): home/lock-screen widget contents; the Notes widget
  crash loop is gone.
- **Spotlight / Proactive** (`searchd`, core/spotlight agents, `duetexpertd`,
  `coreduetd`, `biomed`, …): Spotlight search, Siri suggestions, Proactive.
- **Photos** (`assetsd`, `photoanalysisd`, `mediaanalysisd`, `cloudphotod`,
  `mediaartworkd`, `medialibraryd`): Photos app, photo analysis/cloud.
- **Apple ID / App Store / iCloud** (`identityservicesd`, `imagent`, `apsd`,
  `appstored`, `itunes*`, `ams*`, `akd`, `appleaccountd`, `cloudd`,
  `icloud.*`): sign-in, App Store, iCloud, Find My, push.
- **Location / Maps / Weather** (`locationd`, `geod`, `navd`, `routined`,
  `Maps.*`, `weatherd`): location services and Weather.
- **Home / Health / Fitness** (`homed`, `healthd`, `fitcore`, …).
- **Continuity / AirDrop / Handoff / developer pairing** (`rapportd`,
  `sharingd`, `useractivityd`, `dt.remotepairingdeviced`, …).
- **Telephony leftovers / voicemail / CarPlay / printing / Game Center /
  Wallet / NFC / telemetry.  (The baseband was never driven by this port.)

## Deliberately kept

`launchd`, SpringBoard, `backboardd`, `runningboardd`, `logd`, `notifyd`,
`configd`, `wifid`, `mDNSResponder`, `lockdownd`, `keybagd`, `securityd`,
`installd`, `containermanagerd`, `lsd`, `cfprefsd`, `mediaserverd`,
accessibility/HID/touch, and Bluetooth/FairPlay (`bluetoothd`,
`bluetoothuserd`, `fairplayd.H2`, `fairplaydeviceidentityd`) — the donor
history shows removing the Bluetooth/FairPlay jobs can stall the boot.
