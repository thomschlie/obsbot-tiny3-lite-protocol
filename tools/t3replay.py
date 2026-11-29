#!/usr/bin/env python3
"""Replay commands of docs/protocol.md from Linux, read them back and restore.

Needs t3raw.py next to it. THIS CHANGES THE CAMERA: the sleep test parks and lifts the gimbal,
the tracking tests switch AI tracking on, which moves it.

Tests with a read-back save the current value and put it back (also after an error or
Ctrl-C), then print PASS or FAIL. Tests without a read-back cannot know your value: they print
SENT, LEAVE A FIXED VALUE BEHIND (the last argument of their entry in TESTS), and only run with
--unreadable. A test whose current value could not be put back is skipped (PRECONDITION).

Usage: t3replay.py [-d DEVICE] [--unreadable] (--all | NAME_SUBSTRING...)
Never touches receiver 0x0d, the CDC port, the microphone switch or the gimbal directly.
Standard library only; run with python3 -I.
"""
import argparse
import os
import signal
import struct
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
DEV = "/dev/v4l/by-id/usb-Remo_Tech_Co.__Ltd._OBSBOT_Tiny_3_Lite-video-index0"


def t3(dev, *args):
    r = subprocess.run([sys.executable, "-I", os.path.join(HERE, "t3raw.py"), "-d", dev, *args],
                       capture_output=True, text=True)
    if r.returncode:
        raise RuntimeError((r.stderr or r.stdout).strip())
    return r.stdout


def status(dev):
    return bytes.fromhex(t3(dev, "status").strip())


def v3get(dev, rcv, cmd, payload=""):
    out = t3(dev, "get", rcv, cmd, *([payload] if payload else []))
    return bytes.fromhex(out.split("payload=")[-1].strip())


def need(data, n):
    if len(data) < n:
        raise RuntimeError(f"reply too short: {len(data)} bytes, need {n}")
    return data


def u32(*v):
    return b"".join(struct.pack("<I", x & 0xFFFFFFFF) for x in v).hex()


def f32(x):
    return struct.pack("<f", x).hex()


def S(off, mask=0xFF, shift=0):
    return lambda dev: (status(dev)[off] & mask) >> shift


def AI(param):
    return lambda dev: int.from_bytes(need(v3get(dev, "04", "5484", u32(0, param)), 1)[:4], "little")


def SLEEP_TIME(dev):
    s = status(dev)
    return int.from_bytes(s[10:12], "little", signed=True)


def le16(v):
    return (v & 0xFFFF).to_bytes(2, "little").hex()


def WB(dev):
    return need(v3get(dev, "02", "2a82"), 28)[:28]


def wb_restore(v):
    """Auto mode ignores kelvin and gains, so write both in manual mode first, then v."""
    sub = int.from_bytes(v[8:12], "little")
    manual = [u32(0xFF) + v[4:8].hex() + u32(s) + v[12:].hex() for s in (1 - sub, sub)]
    return [["set", "02", "2ac2", p] for p in manual + [v.hex()]]


def tlv(fmt):
    """Restore a sel6 value: fmt gets the value read before."""
    return lambda v: [sel6(fmt.format(v))]


def ai_restore(p):
    return lambda v: [["set", "04", "5444", u32(0, p, v)]]


# name, set (list of t3raw arg lists), read-back fn or None, expected,
# restore: function of the value read before, or (without read-back) a fixed list
def sel6(h):
    return ["sel6", h]


TESTS = [
    ("HDR on", [sel6("010101")], S(6), 1, tlv("0101{:02x}")),
    ("AE mode global", [sel6("030100")], S(7), 0, tlv("0301{:02x}")),
    ("Field of view medium", [sel6("040101")], S(17), 1, tlv("0401{:02x}")),
    ("Auto-sleep time 30 s", [sel6("0b021e00")], SLEEP_TIME, 30, lambda v: [sel6("0b02" + le16(v))]),
    ("Sleep background 1", [sel6("0e020001")], S(27), 1, tlv("0e0200{:02x}")),
    ("Sleep background mirror", [sel6("0e020201")], S(29), 1, tlv("0e0202{:02x}")),
    ("Mic during sleep on", [sel6("130101")], S(16), 1, tlv("1301{:02x}")),
    ("Mirror image on", [sel6("140101")], S(19), 1, tlv("1401{:02x}")),
    ("Voice cmd Hi Tiny on", [sel6("15020001")], S(21, 0x01), 1, tlv("150200{:02x}")),
    ("Voice cmd Track Me on", [sel6("15020201")], S(21, 0x04, 2), 1, tlv("150202{:02x}")),
    ("Voice language Chinese", [sel6("15026500")], S(20), 0, tlv("150265{:02x}")),
    ("Voice zoom factor 3.0", [sel6("15026442")], S(22), 0x42, tlv("150264{:02x}")),
    ("Tracking mode voice", [sel6("16020700")], S(24), 7, tlv("1602{:02x}00")),
    ("Tracking mode hand", [sel6("16020300")], S(24), 3, tlv("1602{:02x}00")),
    ("Auto zoom upper body", [sel6("16020f02")], S(42), 2, tlv("16020f{:02x}")),
    ("Status light brightness 1", [sel6("1a0101")], S(33), 1, tlv("1a01{:02x}")),
    ("Audio mode directional", [sel6("22020002")], S(40, 0xF8, 3), 2, tlv("220200{:02x}")),
    ("Voice range forward", [sel6("240101")], S(46, 0x02, 1), 1, tlv("2401{:02x}")),
    ("Sound-source tracking off", [sel6("250100")], S(46, 0x01), 0, tlv("2501{:02x}")),
    ("Gesture Locked Target on", [["set", "04", "3444", "0100000001"]], S(1), 1,
     lambda v: [["set", "04", "3444", "01000000%02x" % v]]),
    ("Zone tracking on", [["set", "04", "5444", u32(0, 3, 1)]], AI(3), 1, ai_restore(3)),
    ("Tracking speed 0 (Center 'slow')", [["set", "04", "5444", u32(0, 5, 0)]], AI(5), 0, ai_restore(5)),
    ("AF mode global", [["set", "02", "3602", u32(0)]], S(13), 0,
     lambda v: [["set", "02", "3602", u32(v)]]),
    ("Sleep", [["set", "02", "a0c2", u32(1)]], S(2), 1, lambda v: [["set", "02", "a0c2", u32(v)]]),
    ("WB manual 4500 K (0x2ac2)", [["set", "02", "2ac2", u32(0xFF, 4500, 0, 127, 127, 28, 28)]],
     WB, bytes.fromhex(u32(0xFF, 4500, 0, 127, 127, 28, 28)),
     wb_restore),
    ("Audio input built-in", [["set", "02", "8942", "00"]], S(40, 0x07), 0,
     lambda v: [["set", "02", "8942", "%02x" % v]]),
    # No read-back (uvcvideo caches control values, so V4L2 cannot help either).
    ("Digital zoom 2.0x (0x1942)", [["set", "02", "1942", u32(8, 200)]], None, None,
     [["set", "02", "1942", u32(8, 100)]]),
    ("Gesture zoom on", [["set", "04", "3444", "0200000001"]], None, None,
     [["set", "04", "3444", "0200000000"]]),
    ("Gesture zoom factor 3.0", [["set", "04", "3444", u32(8) + f32(3.0)]], None, None,
     [["set", "04", "3444", u32(8) + f32(2.0)]]),
    ("View and gimbal reversed", [["set", "04", "3f44", "0400000001"]], None, None,
     [["set", "04", "3f44", "0400000000"]]),
    ("Direct phone connection off", [["set", "02", "d102", "00"]], None, None,
     [["set", "02", "d102", "01"]]),
    ("Hand tracking left hand", [["set", "04", "2044", "0400000001"]], None, None,
     [["set", "04", "2044", "0400000000"]]),
]


# Run only if the current state can be put back afterwards.
PRECONDITION = {
    "Field of view medium": (lambda d: status(d)[17] <= 2, "zoomed in, field of view unknown"),
    "Tracking mode voice": (lambda d: status(d)[24] == 0, "a tracking mode is on"),
    "Tracking mode hand": (lambda d: status(d)[24] == 0, "a tracking mode is on"),
}


def run(dev, name, sets, read, want, restore):
    """One test; returns True unless it failed."""
    if name in PRECONDITION and not PRECONDITION[name][0](dev):
        print(f"SKIP  {name} ({PRECONDITION[name][1]})")
        return True
    before = read(dev) if read else None
    undo = restore(before) if read else restore
    got = None
    try:
        for s in sets:
            t3(dev, *s)
        time.sleep(3.0)      # the status block lags up to ~3 s
        got = read(dev) if read else None
    finally:
        old = signal.signal(signal.SIGINT, signal.SIG_IGN)      # finish the restore
        for r in undo:                                          # try every one
            try:
                t3(dev, *r)
            except RuntimeError as e:
                print(f"RESTORE FAILED for {name}: t3raw.py {' '.join(r)} ({e})")
        signal.signal(signal.SIGINT, old)
        time.sleep(3.0)
    if read is None:
        print(f"SENT  {name} (left at the fixed value)")
        return True
    after = read(dev)
    ok = got == want and after == before
    show = lambda v: v.hex() if isinstance(v, bytes) else v
    print(f"{'PASS' if ok else 'FAIL'}  {name}: before={show(before)} set->{show(got)} "
          f"(want {show(want)}) restored->{show(after)}")
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-d", "--device", default=DEV)
    ap.add_argument("--all", action="store_true", help="every test with a read-back")
    ap.add_argument("--unreadable", action="store_true",
                    help="also tests without a read-back; they leave fixed values behind")
    ap.add_argument("only", nargs="*")
    a = ap.parse_args()
    if not a.all and not a.only:
        ap.error("name tests, or pass --all")
    for sig in (signal.SIGTERM, signal.SIGHUP):              # restore on these too
        signal.signal(sig, signal.default_int_handler)
    fails = 0
    for name, sets, read, want, restore in TESTS:
        if a.only and not any(o.lower() in name.lower() for o in a.only):
            continue
        if read is None and not a.unreadable:
            print(f"SKIP  {name} (no read-back, needs --unreadable)")
            continue
        try:
            fails += not run(a.device, name, sets, read, want, restore)
        except RuntimeError as e:
            fails += 1
            print(f"ERROR {name}: {e}")
    sys.exit(1 if fails else 0)


if __name__ == "__main__":
    main()
