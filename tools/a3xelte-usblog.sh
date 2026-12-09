#!/bin/sh
# a3xelte-usblog.sh [NAME] - live kernel console of the phone over USB (patch 0328, boot-arg a3usb=1).
# Waits for the phone's CDC-ECM interface (host MAC 02:00:5e:77:a3:01), gives it 192.168.7.1/24
# (pkexec; NetworkManager is told to leave it alone), then prints the UDP stream the kernel sends
# to port 5140 and saves it to hwlogs/live-NAME-DATE.txt. Ctrl-C ends it.
set -eu
name=${1:-live}
out=hwlogs/live-$name-$(date +%Y%m%d-%H%M%S).txt
mac=02:00:5e:77:a3:01
echo "waiting for the phone's USB Ethernet ($mac) ..."
while :; do
	ifc=$(ip -o link | awk -v m="$mac" 'tolower($0) ~ m { sub(":", "", $2); print $2; exit }')
	[ -n "$ifc" ] && break
	sleep 1
done
echo "interface $ifc"
# A NetworkManager profile bound to the phone's MAC gives the address on every enumeration
# (created once; pkexec asks for the password only that time).
if command -v nmcli >/dev/null && ! nmcli -t -f NAME con show | grep -qx a3xelte-usblog; then
	pkexec nmcli con add type ethernet con-name a3xelte-usblog ifname '*' ethernet.mac-address "$mac" \
		ipv4.method manual ipv4.addresses 192.168.7.1/24 ipv6.method disabled connection.autoconnect yes ||
		echo "could not create the NetworkManager profile"
fi
for _ in 1 2 3 4 5; do ip -4 addr show dev "$ifc" | grep -q 192.168.7.1/ && break; sleep 1; done
if ! ip -4 addr show dev "$ifc" | grep -q 192.168.7.1/; then
	pkexec sh -c "nmcli dev set '$ifc' managed no 2>/dev/null; ip addr add 192.168.7.1/24 dev '$ifc'; ip link set '$ifc' up" ||
		echo "pkexec failed; listening anyway (the stream is sent to 255.255.255.255)"
fi
echo "saving to $out"
exec python3 -I -u -c '
import socket, sys
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
s.bind(("", 5140))
with open(sys.argv[1], "ab") as f:
    while True:
        d, a = s.recvfrom(2048)
        f.write(d); f.flush()
        sys.stdout.write(d.decode("utf-8", "replace")); sys.stdout.flush()
' "$out"
