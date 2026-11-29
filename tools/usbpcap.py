#!/usr/bin/env python3
"""Decode a USBPcap capture (pcap, linktype 249) of the OBSBOT camera.

Prints one line per interesting transfer:
  - UVC class control requests (SET_CUR/GET_CUR/... to units/terminals), with selector,
    unit id and data — the vendor extension unit (unit 2) carries OBSBOT's commands;
  - bulk/interrupt traffic on non-video endpoints (CDC ACM serial = COM3), hex dump.
Video (bulk EP 0x81) and audio (iso EP 0x82) payloads are skipped.

Usage: usbpcap.py CAPTURE.pcap [--all] [--unit N]
Times are seconds since the first packet. Standard library only; run with python3 -I.
"""
import argparse
import struct
import sys

UVC_REQ = {0x01: "SET_CUR", 0x81: "GET_CUR", 0x82: "GET_MIN", 0x83: "GET_MAX",
           0x84: "GET_RES", 0x85: "GET_LEN", 0x86: "GET_INFO", 0x87: "GET_DEF"}
STD_REQ = {0x06: "GET_DESCRIPTOR", 0x09: "SET_CONFIGURATION", 0x0B: "SET_INTERFACE",
           0x00: "GET_STATUS", 0x01: "CLEAR_FEATURE", 0x03: "SET_FEATURE"}
CDC_REQ = {0x20: "SET_LINE_CODING", 0x21: "GET_LINE_CODING", 0x22: "SET_CONTROL_LINE_STATE"}
SKIP_EP = {0x81, 0x82}          # video bulk in, audio iso in


def packets(path):
    with open(path, "rb") as f:
        gh = f.read(24)
        magic = struct.unpack("<I", gh[:4])[0]
        if magic not in (0xA1B2C3D4, 0xA1B23C4D):
            raise SystemExit(f"{path}: not a little-endian pcap")
        if struct.unpack("<I", gh[20:24])[0] != 249:
            raise SystemExit(f"{path}: linktype is not USBPcap (249)")
        nano = magic == 0xA1B23C4D
        while True:
            rh = f.read(16)
            if len(rh) < 16:
                return
            sec, frac, incl, _orig = struct.unpack("<IIII", rh)
            yield sec + frac / (1e9 if nano else 1e6), f.read(incl)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("capture")
    ap.add_argument("--all", action="store_true")
    ap.add_argument("--unit", type=int)
    a = ap.parse_args()
    show_all, unit_filter = a.all, a.unit
    t0 = None
    pending = {}                  # irp id -> (time, setup) for control requests
    for ts, pkt in packets(a.capture):
        t0 = ts if t0 is None else t0
        t = ts - t0
        hlen, irp, status, func, info, bus, dev, ep, xfer, dlen = struct.unpack(
            "<HQIHBHHBBI", pkt[:27])
        out = not (info & 1)      # info bit 0: 1 = PDO->FDO (completion)
        data = pkt[hlen:]
        if xfer == 2:             # control
            stage = pkt[27]
            if stage == 0 and len(data) >= 8:          # SETUP; OUT data rides along after it
                pending[irp] = (t, data[:8], data[8:])
            elif stage == 1 and irp in pending and data:   # DATA stage (if recorded separately)
                pt, setup, _ = pending[irp]
                pending[irp] = (pt, setup, data)
            elif stage == 3 and irp in pending:        # COMPLETE
                pt, setup, d = pending.pop(irp)
                if not d and data:
                    d = data
                line = describe(setup, d, status, unit_filter, show_all)
                if line:
                    print(f"{pt:9.3f} dev{dev} {line}")
        elif ep not in SKIP_EP:          # never dump video or audio: it is the camera's picture and sound
            if data and (xfer in (1, 3)):              # interrupt / bulk with payload
                kind = "BULK" if xfer == 3 else "INT"
                direction = "IN " if ep & 0x80 else "OUT"
                print(f"{t:9.3f} dev{dev} {kind} {direction} ep{ep:#04x} len={len(data)}: {data.hex()}")


def describe(setup, data, status, unit_filter, show_all):
    bm, req, wval, widx, wlen = struct.unpack("<BBHHH", setup)
    typ = (bm >> 5) & 3       # 0 std, 1 class, 2 vendor
    rcpt = bm & 0x1F
    ok = "" if status == 0 else f" status={status:#x}"
    if typ == 1 and rcpt == 1:                         # class request to interface
        iface, ent = widx & 0xFF, widx >> 8
        if req in CDC_REQ:
            return f"CDC {CDC_REQ[req]} if{iface} wValue={wval:#06x} data={data.hex()}{ok}"
        name = UVC_REQ.get(req, f"req{req:#04x}")
        if unit_filter is not None and ent != unit_filter:
            return None
        sel = wval >> 8
        v3 = v3_frame(data) if sel == 0x02 else None
        if v3:
            return f"UVC {name:8} unit={ent} sel={sel:#04x} {v3}{ok}"
        d = data.rstrip(b"\0")
        return (f"UVC {name:8} unit={ent} sel={sel:#04x} if{iface} len={wlen} "
                f"data={d.hex() if d else '00…'}{ok}")
    if typ == 2:
        return f"VENDOR bm={bm:#04x} req={req:#04x} wValue={wval:#06x} wIndex={widx:#06x} data={data.hex()}{ok}"
    if show_all:
        return f"STD {STD_REQ.get(req, hex(req))} bm={bm:#04x} wValue={wval:#06x} wIndex={widx:#06x}{ok}"
    return None


def v3_frame(b):
    """Decode an OBSBOT framed-V3 command (see obsbot-tiny3-linux PROTOCOL.md).

    Header: aa flags seq(u16) len(u16)=0x0c token(u16) sender receiver cmd(u16); when
    flags & 0x20 a nested segment len2(u16) token2(u16) payload[len2] follows. Bytes after
    that are stale buffer contents and are dropped. Flags 0x4x frames (seen for camera cmds
    0xad82/0xadc2) carry the same nested segment with a protobuf-encoded payload.
    """
    if len(b) < 12 or b[0] != 0xAA:
        return None
    flags, seq = b[1], int.from_bytes(b[2:4], "little")
    snd, rcv, cmd = b[8], b[9], int.from_bytes(b[10:12], "little")
    payload = ""
    if flags & 0x60 and len(b) >= 16:          # 0x20: binary payload, 0x40: protobuf-like payload
        n = int.from_bytes(b[12:14], "little")
        payload = b[16:16 + n].hex()
    return f"V3 flags={flags:#04x} seq={seq:#06x} {snd:#04x}->{rcv:#04x} cmd={cmd:#06x} payload={payload}"


if __name__ == "__main__":
    main()
