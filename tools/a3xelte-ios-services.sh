#!/bin/sh
# a3xelte-ios-services.sh disable|enable [HOST]
#
# Toggle the launchd jobs listed in a3xelte-ios-disabled-services.txt on the
# phone through its SSH server (key auth).  The state is persistent in
# /private/var/db/com.apple.xpc.launchd/disabled.plist; jobs that are already
# running keep running until the next reboot.
set -eu

usage() { sed -n '2,9p' "$0" >&2; exit 2; }
[ $# -ge 1 ] || usage
action=$1
host=${2:-192.168.0.37}
case $action in disable|enable) ;; *) usage ;; esac
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
list=$here/a3xelte-ios-disabled-services.txt
[ -s "$list" ] || { echo "missing $list" >&2; exit 1; }

# The remote dash reads the list from stdin; it has no awk.
ssh -o ConnectTimeout=10 -o BatchMode=yes "root@$host" "
	while read -r l; do
		case \$l in ''|'#'*) continue ;; esac
		if /bin/launchctl $action system/\$l; then
			echo \"$action \$l\"
		else
			echo \"FAIL \$l\"
		fi
	done
	echo done
" < "$list"
echo "reboot the phone to apply; ssh returns ~3-4 min after boot"
