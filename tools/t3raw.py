#!/usr/bin/env python3
"""Send one OBSBOT framed-V3 command over the UVC extension unit and print the reply.

For replaying commands seen in OBSBOT Center captures (docs/protocol.md).
Frame layout and CRC as in obsbot-tiny3-linux's PROTOCOL.md (unit 2, selector 0x02).

  t3raw.py [-d /dev/video0] get  RCV CMD [PAYLOAD_HEX]   # flags 0x01 (0x21 with payload), waits for the reply
  t3raw.py [-d /dev/video0] set  RCV CMD PAYLOAD_HEX     # flags 0x25, fire-and-forget
  t3raw.py [-d /dev/video0] set0 RCV CMD                 # flags 0x05: set without payload
  t3raw.py [-d /dev/video0] sel6 TLV_HEX                 # raw TLV on selector 0x06, e.g. 010101 (HDR on)
  t3raw.py [-d /dev/video0] status [OFFSET...]           # selector 0x06 status block (60 bytes)

RCV and CMD in hex (e.g. 04 5484). PAYLOAD_HEX e.g. 0000000005000000.
Example — read AI parameter 5:  t3raw.py get 04 5484 0000000005000000
Only documented frames are sent (allowlists below, docs/protocol.md): command, payload length
and sub-id are checked, the values themselves are NOT. Everything else is refused, including
other GETs, anything to receiver 0x0d but three identification GETs, and the microphone
switch 1c (docs/hazards.md).
"""
import argparse
import ctypes
import fcntl
import os
import sys
import time

UVCIOC_CTRL_QUERY = 0xC0107521
UVC_SET_CUR, UVC_GET_CUR = 0x01, 0x81
UNIT, SEL, SIZE = 2, 0x02, 60

# Allowlists, keyed by (receiver, command). Lengths are those OBSBOT Center sends.
SET = {(0x02, 0xA0C2): {4}, (0x02, 0x1942): {8}, (0x02, 0x3602): {4}, (0x02, 0x2982): {5},
       (0x02, 0x2442): {4}, (0x02, 0x3DC2): {16}, (0x02, 0x2AC2): {28}, (0x02, 0x8942): {1},
       (0x02, 0xD102): {1}, (0x04, 0x0244): {1}, (0x04, 0x6484): {12}, (0x04, 0x6444): {12},
       (0x04, 0x39C4): {20}, (0x04, 0x26C4): {1}, (0x12, 0x700D): {1},
       (0x04, 0x5444): {9, 12}, (0x04, 0x2044): {5, 8}, (0x04, 0x3444): {5, 8},
       (0x04, 0x3F44): {5}}
# Commands whose payload starts with a sub-id: (offset of the u32 id, {id: length})
SUB_IDS = {(0x04, 0x5444): (4, {3: 12, 4: 12, 5: 12, 0x12: 9, 0x13: 12, 0x14: 12, 0x15: 12, 0x16: 12}),
           (0x04, 0x2044): (0, {0: 8, 1: 8, 2: 8, 3: 8, 4: 5}),
           (0x04, 0x3444): (0, {1: 5, 2: 5, 3: 5, 6: 5, 7: 5, 8: 8}),
           (0x04, 0x3F44): (0, {4: 5}),
           (0x02, 0x1942): (0, {8: 8})}
SET0 = {(0x04, 0x3904)}
GET = {(0x02, 0x2A82), (0x04, 0x0104), (0x0D, 0x0408), (0x0D, 0x1808), (0x0D, 0x18C8)}
GET_PAYLOAD = {(0x04, 0x5484): {8, 9}}
# selector 0x06: TLV id -> allowed length bytes
SEL6 = {0x01: {1}, 0x03: {1}, 0x04: {1}, 0x0B: {2}, 0x0E: {2}, 0x13: {1}, 0x14: {1}, 0x15: {2},
        0x16: {2}, 0x18: {1}, 0x1A: {1}, 0x22: {2}, 0x24: {1}, 0x25: {1}, 0x26: {2, 4}}


def check(op, rcv, cmd, payload):
    """Return why this frame must not be sent, or None."""
    key = (rcv, cmd)
    no = "not an allowed frame (docs/protocol.md, docs/hazards.md)"
    if op == "get":
        if not payload:
            return None if key in GET else no
        return None if len(payload) in GET_PAYLOAD.get(key, ()) else no
    if op == "set0":
        return None if key in SET0 and not payload else no
    if len(payload) not in SET.get(key, ()):
        return no
    if key in SUB_IDS:
        off, ids = SUB_IDS[key]
        if ids.get(int.from_bytes(payload[off:off + 4], "little")) != len(payload):
            return no
    return None


def check_tlv(tlv):
    # Missing value bytes are zero (decoded captures drop trailing zeros: "1301" = 13 01 00).
    if len(tlv) < 2 or tlv[1] not in SEL6.get(tlv[0], ()) or len(tlv) > 2 + tlv[1]:
        return "not an allowed TLV (id, length byte, value bytes; docs/hazards.md)"
    return None


class XuQuery(ctypes.Structure):
    _fields_ = [("unit", ctypes.c_uint8), ("selector", ctypes.c_uint8),
                ("query", ctypes.c_uint16), ("size", ctypes.c_uint16),
                ("data", ctypes.POINTER(ctypes.c_uint8))]


def crc16_usb(data):
    crc = 0xFFFF
    for b in data:
        crc ^= b
        for _ in range(8):
            crc = (crc >> 1) ^ 0xA001 if crc & 1 else crc >> 1
    return crc ^ 0xFFFF


def build(flags, seq, rcv, cmd, payload):
    hdr = bytearray([0xAA, flags]) + seq.to_bytes(2, "little") + (12).to_bytes(2, "little")
    hdr += b"\0\0" + bytes([0x0A, rcv]) + cmd.to_bytes(2, "little")
    hdr[6:8] = crc16_usb(hdr[0:6] + b"\0\0" + hdr[8:12]).to_bytes(2, "little")
    frame = bytes(hdr)
    if payload:
        seg = bytearray(len(payload).to_bytes(2, "little") + b"\0\0")
        seg[2:4] = crc16_usb(seg[0:2] + b"\0\0" + payload).to_bytes(2, "little")
        frame += bytes(seg) + payload
    return frame.ljust(SIZE, b"\0")


def xu(fd, query, buf, sel=SEL):
    arr = (ctypes.c_uint8 * SIZE).from_buffer(buf)
    q = XuQuery(UNIT, sel, query, SIZE, arr)
    fcntl.ioctl(fd, UVCIOC_CTRL_QUERY, q)


def status_ops(a):
    """sel6 TLV write, or status block read (docs/status-block.md)."""
    fd = os.open(a.device, os.O_RDWR)
    try:
        if a.op == "sel6":
            if len(a.args) != 1:
                sys.exit("sel6 takes one TLV hex string")
            tlv = bytes.fromhex(a.args[0])
            why = check_tlv(tlv)
            if why:
                sys.exit("refusing: " + why)
            xu(fd, UVC_SET_CUR, bytearray(tlv.ljust(SIZE, b"\0")), sel=0x06)
            print(f"sel6 sent {tlv.hex()}")
            return
        buf = bytearray(SIZE)
        xu(fd, UVC_GET_CUR, buf, sel=0x06)
        if a.args:
            print(" ".join(f"[{int(o)}]={buf[int(o)]:#04x}" for o in a.args))
        else:
            print(buf.hex())
    finally:
        os.close(fd)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("-d", "--device",
                    default="/dev/v4l/by-id/usb-Remo_Tech_Co.__Ltd._OBSBOT_Tiny_3_Lite-video-index0")
    ap.add_argument("op", choices=["get", "set", "set0", "sel6", "status"])
    ap.add_argument("args", nargs="*")
    a = ap.parse_args()
    if a.op in ("sel6", "status"):
        return status_ops(a)
    if len(a.args) < 2:
        sys.exit("RCV and CMD are required")
    a.rcv, a.cmd = a.args[0], a.args[1]
    a.payload = a.args[2] if len(a.args) > 2 else ""
    rcv, cmd, payload = int(a.rcv, 16), int(a.cmd, 16), bytes.fromhex(a.payload)
    why = check(a.op, rcv, cmd, payload)
    if why:
        sys.exit("refusing: " + why)
    seq = (os.getpid() & 0x7FFF) | 0x0100
    flags = {"set": 0x25, "set0": 0x05}.get(a.op, 0x21 if payload else 0x01)
    fd = os.open(a.device, os.O_RDWR)
    try:
        xu(fd, UVC_SET_CUR, bytearray(build(flags, seq, rcv, cmd, payload)))
        print(f"sent flags={flags:#04x} seq={seq:#06x} rcv={rcv:#04x} cmd={cmd:#06x} payload={payload.hex()}")
        if a.op in ("set", "set0"):
            return
        for _ in range(12):
            time.sleep(0.05)
            buf = bytearray(SIZE)
            xu(fd, UVC_GET_CUR, buf)
            # A reply swaps sender and receiver; an echo of the request does not count.
            if buf[0] == 0xAA and int.from_bytes(buf[2:4], "little") == seq \
                    and int.from_bytes(buf[10:12], "little") == cmd and (buf[8], buf[9]) == (rcv, 0x0A):
                if buf[1] != 0x29:
                    sys.exit(f"camera answered without data, flags={buf[1]:#04x}")
                n = int.from_bytes(buf[12:14], "little")
                print(f"reply flags={buf[1]:#04x} payload={bytes(buf[16:16 + n]).hex()}")
                return
        sys.exit("no matching reply")
    finally:
        os.close(fd)


if __name__ == "__main__":
    main()
