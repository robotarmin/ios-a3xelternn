#!/usr/bin/env python3
"""Copy the phone's USERDATA (p23) from TWRP, fetching only the 4 MiB blocks iOS changed.

usage: a3xelte-pull-userdata.py BASE.img OUT.img

Read only on the phone. OUT starts as a copy of BASE (a previous pull or the flashed root
image). TWRP runs one core at 400 MHz, so all cores are brought online with the performance
governor (runtime state only); the phone then md5s every block in 4 parallel streams while
the PC hashes OUT, and only differing blocks are pulled (runs merged), each verified.
OUT is private device data: keep it under out/ (ignored by git).
"""
import hashlib
import os
import shutil
import subprocess
import sys
import threading
import time

NODE = "/dev/block/mmcblk0p23"
BS = 4 * 1024 * 1024
STREAMS = 4


def adb(*args, **kw):
    return subprocess.run(["adb", *args], check=True, capture_output=True, **kw).stdout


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


def main():
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    base, out = sys.argv[1], sys.argv[2]
    if adb("get-state").decode().strip() != "recovery":
        sys.exit("phone not in TWRP")
    psize = int(adb("shell", f"blockdev --getsize64 {NODE}").decode().strip())
    if psize != os.path.getsize(base):
        sys.exit(f"size mismatch: phone {psize}, base {os.path.getsize(base)}")
    if psize % BS:
        sys.exit("partition size is not a multiple of 4 MiB")
    if not os.path.exists(out):
        shutil.copyfile(base, out)
    blocks = psize // BS
    adb("shell", "for c in /sys/devices/system/cpu/cpu[0-9]*; do echo 1 > $c/online 2>/dev/null; done;"
                 " for g in /sys/devices/system/cpu/cpu*/cpufreq/scaling_governor;"
                 " do echo performance > $g 2>/dev/null; done; true")
    t0 = time.time()
    phone, errors, threads = {}, [], []
    per = (blocks + STREAMS - 1) // STREAMS
    for s in range(STREAMS):
        first = s * per
        n = min(per, blocks - first)
        if n > 0:
            t = threading.Thread(target=phone_hashes, args=(first, n, phone, errors))
            t.start()
            threads.append(t)
    local = []
    with open(out, "rb") as f:
        for _ in range(blocks):
            local.append(hashlib.md5(f.read(BS)).hexdigest())
    for t in threads:
        t.join()
    if errors or len(phone) != blocks:
        sys.exit(f"phone hashing failed ({len(phone)}/{blocks} blocks, {errors[:1]})")
    diff = [i for i in range(blocks) if phone[i] != local[i]]
    print(f"hashed {blocks} blocks in {time.time() - t0:.0f} s; {len(diff)} changed "
          f"({len(diff) * 4} MiB)", flush=True)
    runs, i = [], 0
    while i < len(diff):
        j = i
        while j + 1 < len(diff) and diff[j + 1] == diff[j] + 1 and j - i < 63:
            j += 1
        runs.append((diff[i], j - i + 1))
        i = j + 1
    t1, done = time.time(), 0
    with open(out, "r+b") as f:
        for skip, count in runs:
            for attempt in range(3):
                data = adb("exec-out", f"dd if={NODE} bs={BS} skip={skip} count={count} 2>/dev/null")
                ok = len(data) == count * BS and all(
                    hashlib.md5(data[k * BS:(k + 1) * BS]).hexdigest() == phone[skip + k]
                    for k in range(count))
                if ok:
                    break
            else:
                sys.exit(f"block {skip}+{count}: pulled data does not match the phone's hash")
            f.seek(skip * BS)
            f.write(data)
            done += count
            print(f"  {done}/{len(diff)} blocks", end="\r", flush=True)
    dt = time.time() - t1
    print(f"\npulled {done * 4} MiB in {dt:.0f} s; {out} matches the phone", flush=True)


if __name__ == "__main__":
    main()
