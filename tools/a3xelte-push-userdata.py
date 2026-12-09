#!/usr/bin/env python3
"""Write an HFS+ root image to the phone's USERDATA (p23) from TWRP, only the changed 4 MiB blocks.

usage: a3xelte-push-userdata.py IMAGE

Owner-approved partition (A4+). Writes nothing else and never reboots. TWRP's cores are put
online with the performance governor (runtime state only); the phone md5s every block in 4
parallel streams while the PC hashes IMAGE; differing blocks are streamed in merged runs with
`adb shell -T dd` (binary-exact on this TWRP; `adb exec-in` is not) and each run is read
back and compared by hash. The image must be exactly the size of USERDATA and start with an
HFS+/HFSX volume header.
"""
import hashlib
import os
import subprocess
import sys
import threading
import time

NODE = "/dev/block/mmcblk0p23"
BS = 4 * 1024 * 1024
STREAMS = 4


def adb(*args, data=None):
    return subprocess.run(["adb", *args], check=True, capture_output=True, input=data).stdout


def phone_hashes(first, count, out, errors):
    script = (f"i={first}; end={first + count}; while [ $i -lt $end ]; do "
              f"echo $i $(dd if={NODE} bs={BS} skip=$i count=1 2>/dev/null | md5sum); "
              f"i=$((i+1)); done")
    try:
        for line in adb("shell", script).decode().splitlines():
            parts = line.split()
            if len(parts) >= 2:
                out[int(parts[0])] = parts[1]
    except subprocess.CalledProcessError as e:
        errors.append(e)


def phone_run_hashes(skip, count):
    script = (f"i={skip}; end={skip + count}; while [ $i -lt $end ]; do "
              f"dd if={NODE} bs={BS} skip=$i count=1 2>/dev/null | md5sum; i=$((i+1)); done")
    return [l.split()[0] for l in adb("shell", script).decode().splitlines() if l.strip()]


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    img = sys.argv[1]
    if adb("get-state").decode().strip() != "recovery":
        sys.exit("phone not in TWRP")
    size = os.path.getsize(img)
    psize = int(adb("shell", f"blockdev --getsize64 {NODE}").decode().strip())
    if size != psize or size % BS:
        sys.exit(f"size mismatch: phone {psize}, image {size}")
    with open(img, "rb") as f:
        f.seek(1024)
        if f.read(2) not in (b"H+", b"HX"):
            sys.exit("image has no HFS+ volume header")
    if adb("shell", f"grep -c mmcblk0p23 /proc/mounts || true").decode().strip() not in ("", "0"):
        sys.exit("USERDATA is mounted in TWRP; unmount it first")
    blocks = size // BS
    adb("shell", "for c in /sys/devices/system/cpu/cpu[0-9]*; do echo 1 > $c/online 2>/dev/null; done;"
                 " for g in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor;"
                 " do echo performance > $g 2>/dev/null; done; true")
    t0 = time.time()
    phone, errors, threads = {}, [], []
    per = (blocks + STREAMS - 1) // STREAMS
    for s in range(STREAMS):
        first, n = s * per, min(per, blocks - s * per)
        if n > 0:
            t = threading.Thread(target=phone_hashes, args=(first, n, phone, errors))
            t.start()
            threads.append(t)
    local = []
    with open(img, "rb") as f:
        for _ in range(blocks):
            local.append(hashlib.md5(f.read(BS)).hexdigest())
    for t in threads:
        t.join()
    if errors or len(phone) != blocks:
        sys.exit(f"phone hashing failed ({len(phone)}/{blocks} blocks)")
    diff = [i for i in range(blocks) if phone[i] != local[i]]
    print(f"hashed {blocks} blocks in {time.time() - t0:.0f} s; {len(diff)} to write "
          f"({len(diff) * 4} MiB)", flush=True)
    runs, i = [], 0
    while i < len(diff):
        j = i
        while j + 1 < len(diff) and diff[j + 1] == diff[j] + 1 and j - i < 63:
            j += 1
        runs.append((diff[i], j - i + 1))
        i = j + 1
    t1, done = time.time(), 0
    with open(img, "rb") as f:
        for skip, count in runs:
            f.seek(skip * BS)
            data = f.read(count * BS)
            for attempt in range(3):
                # BusyBox 1.22 dd: no iflag=fullblock, so no count either; it writes what each
                # (possibly short) pipe read returns and stops at EOF
                adb("shell", "-T", f"dd of={NODE} bs={BS} seek={skip} 2>/dev/null", data=data)
                if phone_run_hashes(skip, count) == local[skip:skip + count]:
                    break
            else:
                sys.exit(f"blocks {skip}+{count}: read-back does not match after 3 writes")
            done += count
            print(f"  {done}/{len(diff)} blocks written and verified", flush=True)
    adb("shell", "sync")
    print(f"wrote {done * 4} MiB in {time.time() - t1:.0f} s; USERDATA matches {img}", flush=True)


if __name__ == "__main__":
    main()
