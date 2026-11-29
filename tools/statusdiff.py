#!/usr/bin/env python3
"""Show how the OBSBOT status block (unit 2, selector 0x06, GET_CUR) changes in a capture.

Reads the decoded.txt that tools/usbpcap.py writes and prints, for every change of the
60-byte block, the time and the changed byte offsets (old -> new). Offsets are 0-based
into the block as GET_CUR returns it. Standard library only.

Usage: statusdiff.py DECODED.txt [--sel 0x06]
"""
import argparse
import re

ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
ap.add_argument("decoded")
ap.add_argument("--sel", default="0x06")
a = ap.parse_args()
sel = f"0x{int(a.sel, 0):02x}"
pat = re.compile(rf"^\s*([\d.]+) dev\d+ UVC GET_CUR\s+unit=2 sel={sel} .* data=([0-9a-f]+)")
prev = None
for line in open(a.decoded):
    m = pat.match(line)
    if not m:
        continue
    t, data = float(m.group(1)), bytes.fromhex(m.group(2)).ljust(60, b"\0")
    if prev is None:
        print(f"{t:9.3f} initial {data.hex()}")
    elif data != prev:
        ch = [f"[{i}] {prev[i]:02x}->{data[i]:02x}" for i in range(60) if prev[i] != data[i]]
        print(f"{t:9.3f} " + "  ".join(ch))
    prev = data
if prev is None:
    raise SystemExit(f"no GET_CUR data for selector {sel} in {a.decoded}")
