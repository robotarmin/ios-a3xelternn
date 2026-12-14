#!/bin/dash
# a3xelte-idle-sync: keep kern.a3xelte_idle equal to the Auto-Lock interval
# chosen in Settings > Display & Brightness > Auto-Lock.
#
# The LaunchDaemon com.a3xelte.idle runs this in a loop (20 s period, so a
# change made in Settings takes effect within one period).  Settings and
# SpringBoard keep the value in a SpringBoard preference plist; the key name
# is AutoLockTimeout (SpringBoard's SBIdleTimerGlobalStateMonitor asks MC for
# the same value; the port has no working SpringBoard idle timer, so the
# kernel timer is the one that turns the panel off).
#
# 0 = never; with no key anywhere the kernel keeps its own default.
PATH=/bin:/usr/bin:/usr/sbin:/usr/local/bin
PREFS=/private/var/mobile/Library/Preferences
LOG=/private/var/log/a3xelte-idle.log
KEYS="AutoLockTimeout SBAutoLockTime"

# read_key PLIST -> first numeric value of one of $KEYS on stdout, else nothing.
# plutil cannot extract a single key on 20H392, so convert a copy to JSON.
read_key() {
	[ -f "$1" ] || return 0
	rm -f /tmp/a3xelte-idle.plist /tmp/a3xelte-idle.json
	cp "$1" /tmp/a3xelte-idle.plist 2>/dev/null || return 0
	plutil -convert json /tmp/a3xelte-idle.plist >/dev/null 2>&1 || return 0
	[ -f /tmp/a3xelte-idle.json ] || return 0
	for k in $KEYS; do
		grep -o -E "\"$k\"[[:space:]]*:[[:space:]]*[0-9]+" /tmp/a3xelte-idle.json |
			grep -o -E '[0-9]+$'
	done | sed -n 1p
}

while :; do
	v=$(read_key "$PREFS/com.apple.springboard.idleTimer.plist")
	[ -n "$v" ] || v=$(read_key "$PREFS/com.apple.springboard.plist")
	[ -n "$v" ] || v=120
	case $v in *[!0-9]*) v=120 ;; esac
	cur=$(sysctl -n kern.a3xelte_idle 2>/dev/null)
	if [ "$cur" != "$v" ] &&
		sysctl -w "kern.a3xelte_idle=$v" >/dev/null 2>&1; then
		echo "a3xelte-idle: ${cur:-unset} -> $v" >> "$LOG"
	fi
	sleep 20
done
