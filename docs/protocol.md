# Protocol

Levels are defined in the [README](../README.md#how-far-to-trust-a-row). Read
[hazards](hazards.md) first.

## Transports

All control goes through UVC extension unit **2**
(GUID `9a1e7291-6843-4683-6d92-39bc7906ee49`); every selector used here is 60 bytes.

| Selector | Format | Use |
| --- | --- | --- |
| `0x02` | framed "V3" commands; the reply to a GET is read with the next `GET_CUR` | most commands |
| `0x06` | raw TLV `id len value…` (`SET_CUR`); [status block](status-block.md) (`GET_CUR`) | simple switches |
| `0x04` | not published | OBSBOT Center reads files from the camera over it (Captured) |

Standard UVC controls cover focus, exposure compensation, anti-flicker and the image
values. The camera also has a CDC ACM port, which OBSBOT Center uses (heartbeat command
`0xae42` every 0.5 s, and a target-box stream). We have not used it from Linux.

## V3 frame

60 bytes, zero-padded, little-endian:

| Offset | Field |
| --- | --- |
| 0 | `0xAA` |
| 1 | flags |
| 2–3 | sequence number (echoed in the reply) |
| 4–5 | `0x000C` |
| 6–7 | CRC-16/USB over bytes 0–5, `00 00`, bytes 8–11 |
| 8 | sender, `0x0A` = host |
| 9 | receiver: `0x02` camera, `0x03` gimbal, `0x04` AI, `0x0d` upgrade (see [hazards](hazards.md)) |
| 10–11 | command |
| 12–13 | payload length (only with a payload) |
| 14–15 | CRC-16/USB over bytes 12–13, `00 00`, payload |
| 16… | payload |

Flags: `0x01` get, `0x21` get with payload, `0x05` set without payload, `0x25` set, `0x29`
reply with data (`0x49` was also seen; `0x09` and `0x89` carry none), `0x41` / `0x45` get / set with a protobuf-style payload.
**The flags, not the low byte of the command, tell get from set** (`0x6484` and `0x3984`
are sets). A GET with a payload can therefore act like a set.

In a reply, sender and receiver are swapped. The camera keeps the previous reply in the
mailbox: accept one only if sequence number and command match, and poll a few times
(`t3raw.py`: 12 times at 50 ms, and only flags `0x29` counts as data).

## Commands

`sel6` = raw TLV on selector `0x06`. `t3raw.py` sends only a subset of these, see [hazards](hazards.md). "V3 rr" = framed command to receiver `rr`. `u32` and
`f32` are little-endian. "FW" is the firmware the level was reached on: `both`, `.8` =
6.5.8.14, `.11` = 6.5.11.1. For Captured rows it is the firmware during the capture.

### Power and sleep

| Function | Where | Command | Payload / values | Read back | Level | FW |
| --- | --- | --- | --- | --- | --- | --- |
| Sleep / wake | V3 02 | `0xa0c2` | u32: 0 wake, 1 sleep | status 2, 9 | Effect on .8 (sleep: LED off, gimbal parks); Stored on .11 | both |
| Microphone during sleep | sel6 | `13 01 v` | 0 off, 1 on | status 16 | Stored | both |
| Auto-sleep time | sel6 | `0b 02 <s16>` | 30, 120, 600 s; Center turns it off by writing the negated time (-600) | status 10–11 | Stored | both |
| Sleep background | sel6 | `0e 02 00 i` | 0 black, 1, 2 preset images | status 27 | Stored | both |
| Sleep background mirror | sel6 | `0e 02 02 v` | 0/1 | status 29 | Stored | both |

### AI tracking

| Function | Where | Command | Payload / values | Read back | Level | FW |
| --- | --- | --- | --- | --- | --- | --- |
| Human tracking on / off | sel6 | `16 02 02 z` / `16 02 00 00` | z = auto zoom, see [below](#auto-zoom-numbering) | status 24 | Effect (gimbal follows; needs a person in view) | .8 |
| Hand / voice tracking mode | sel6 | `16 02 03 00` / `16 02 07 00` | | status 24 | Stored | both |
| Human single / group | sel6 | `16 02 0e g` after `16 02 02 00` | g: 0 single, 1 group | not identified | Captured | .8 |
| Auto zoom | sel6 | `16 02 0f z` | 0 off, 1 full body, 2 upper body, 3 close-up, 5 headless, 6 lower body | status 42 | Stored | both |
| Tracking speed | V3 04 | `0x5444` | `u32 0, u32 5, u32 v`; Center: 0 slow, 2 standard, 3 fast (1 is also slow). Center sends `[0,4,0]` before each speed write | `0x5484` `[0,5]` | Effect for 1 and 3 (.8); Stored for 0 (both) and 2 (.11) | both |
| Zone tracking | V3 04 | `0x5444` | `u32 0, u32 3, u32 v`, 0/1 | `0x5484` `[0,3]` | Stored | both |
| Zone: auto-track new target | V3 04 | `0x5444` | `[0, 0x12, u8 v]` | — | Captured | .8 |
| Zone: tracking range | V3 04 | `0x5444` | `[0, 0x13…0x16, f32]` pan min/max, tilt min/max in degrees, default -100/100/-30/30 | — | Captured | .8 |
| Zone: further values on "Done" | V3 04 | `0x13c4`, `0x4e84`, `0x0844`, `0x6884`, `0x0444` | not decoded (`0x13c4 i` clears non-tracking areas 0–2) | — | Captured | .8 |
| Sound-source assisted tracking | sel6 | `25 01 v` | 0/1 | status 46 bit 0 | Stored | both |
| Voice tracking range | sel6 | `24 01 v` | 0 omnidirectional, 1 forward | status 46 bit 1 | Stored | both |
| Hand tracking: which hand | V3 04 | `0x2044` | `u32 4, u8 v`: 0 right, 1 left | — | Sent | both |
| Hand tracking: range | V3 04 | `0x2044` | `u32 0…3, f32`; default pan -45/45, tilt -30/30 | — | Captured | .8 |
| Hand tracking: settings menu open / close | sel6 + V3 04 | `18 01 v`, `0x26c4 [u8 w]` | open: v = 1, w = 0; close: v = 0, w = 1 | — | Captured | .8 |
| Gimbal-menu keepalive | V3 12 | `0x700d` | `3d`, every 1 s while a zone or hand menu is open | — | Captured | .8 |
| AI target-box stream | V3 02 | `0xad82` get / `0xadc2` set (protobuf) | flags `0x45`: Center sends `08 01 12 02 08 01` when tracking goes on and `08 01 12 00` when it goes off; we infer that they start and stop the box stream on the CDC port. GET payload not decoded | — | Captured | .8 |

### Gestures

| Function | Where | Command | Payload / values | Read back | Level | FW |
| --- | --- | --- | --- | --- | --- | --- |
| Gesture: lock target | V3 04 | `0x3444` | `u32 1, u8 v` | status 1 | Stored | both |
| Gesture: zoom | V3 04 | `0x3444` | `u32 2, u8 v` | — | Sent | both |
| Gesture: dynamic zoom | V3 04 | `0x3444` | `u32 3, u8 v` | — | Captured | .8 |
| Gesture: direction flip | V3 04 | `0x3444` | `u32 7, u8 v` | — | Captured | .8 |
| Gesture: zoom factor | V3 04 | `0x3444` | `u32 8, f32` 1.0–4.0 (Center also sends `0x1942` to 02, `[8, u32 x*100]`) | — | Sent | both |

### Voice commands

| Function | Where | Command | Payload / values | Read back | Level | FW |
| --- | --- | --- | --- | --- | --- | --- |
| Voice command on / off | sel6 | `15 02 n v` | n: 0 Hi Tiny, 1 Sleep Tiny, 2 Track Me, 3 Unlock Me, 4 Zoom in, 5 Zoom out, 6 Position 1/2/3 | status 21 bit n | Stored | both |
| Voice zoom factor | sel6 | `15 02 64 z` | 0–100 = 1.00–4.00× | status 22 | Stored | both |
| Voice language | sel6 | `15 02 65 v` | 0 Chinese, 1 English | status 20 | Stored | both |

### Gimbal, zoom, presets

| Function | Where | Command | Payload / values | Read back | Level | FW |
| --- | --- | --- | --- | --- | --- | --- |
| Manual gimbal control | V3 04 | `0x0244` | u8: Center sends 0 before a move and 1 after it | — | Effect | .8 |
| Gimbal velocity (joystick) | V3 04 | `0x6484` | `f32 0, f32 tilt, f32 pan`, apparently deg/s (sign and range not measured). **The gimbal moves until you send zeros** | — | Effect | both |
| Gimbal reset (centre) | V3 04 | `0x3904` | none (flags `0x05`) | — | Effect | both |
| Gimbal move to angle | V3 04 | `0x6444` | 3 × f32, -1000 leaves an axis alone; seen as (-1000, tilt, pan) | — | Captured | .8 |
| Digital zoom | V3 02 | `0x1942` | `u32 8, u32 z`, z = factor × 100 (100–400) | status 4, 17 (not UVC zoom: uvcvideo caches it) | Effect | both |
| Zoom (UVC) | UVC CT unit 1 | `ZOOM_ABSOLUTE` | 0–100 = 1–4× | `GET_CUR` | Effect | .8 |
| Field of view | sel6 | `04 01 v` | 0 wide, 1 medium, 2 narrow | status 17 | Effect (.8); Stored (.11) | both |
| Preset save / update | V3 04 | `0x3944` | `u32 slot` (0–2) + 20-byte position, not fully understood | — | Sent (recall did not visibly return) | .8 |
| Preset name | V3 04 | `0x3a84` | `u32 slot` + ASCII | — | Sent | .8 |
| Preset recall | V3 04 | `0x39c4` | `u32 slot, 4 × f32 1.0` | — | Sent (not confirmed) | .8 |
| Preset delete | V3 04 | `0x3984` | `u32 slot` (Center also sends `0x3d84` with cleared settings) | — | Sent | .8 |
| Preset extra settings | V3 04 | `0x3d84`, `0x1d44`, `0x3e04` | not decoded. **Do not send `0x3e04`**, see [hazards](hazards.md) | — | Captured | .8 |
| Preset / position as initial state | V3 04 | `0x3ec4`, `0x3e44`, `0x1c84` | not decoded | — | Captured | .8 |
| Initial state: zero position | V3 04 + 03 | `0x0504` (flags `0x05`), then gimbal `0x00c3` with zeros | — | — | Captured | .8 |

### Image

| Function | Where | Command | Payload / values | Read back | Level | FW |
| --- | --- | --- | --- | --- | --- | --- |
| HDR | sel6 | `01 01 v` | 0/1 | status 6 | Stored | both |
| Auto focus, manual focus | UVC CT unit 1 | `FOCUS_AUTO`, `FOCUS_ABSOLUTE` | focus 0–100 | status 14, 15 | Effect | .8 |
| Auto focus mode | V3 02 | `0x3602` | u32: 0 global, 1 face | status 13 | Stored | both |
| Auto exposure mode | sel6 | `03 01 v` | 0 global, 1 face | status 7 | Stored | both |
| Exposure compensation | UVC PU unit 3 | `BACKLIGHT_COMPENSATION` (sic) | 9 = 0 EV, 15 = +2 EV, steps of 1/3 EV | `GET_CUR` | Effect | .8 |
| Auto exposure on/off and shutter | V3 02 | `0x2982` | `u8 mode, u32 t`: mode 1 manual (t in 100 µs, 330 = 1/30), 2 auto (Center sends t = 1 or 20); Center sends `0x2442` `[1]` before manual | — | Effect | .8 |
| ISO limits (auto exposure) | V3 02 | `0x3dc2` | `u32 lo, u32 hi` + 8 stale bytes; 100…12800 in powers of two | — | Captured | .8 |
| ISO (manual exposure) | — | — | no command carrying the typed ISO value seen | — | not found | .8 |
| Exposure curve point | sel6 | `26 04 01 01 x y`, delete `26 02 01 00` | x, y 0–255 | — | Captured | .8 |
| White balance | V3 02 | `0x2ac2` | 7 × u32, [below](#white-balance) | get `0x2a82` | Effect (auto and colour temperature) | both |
| Anti-flicker | UVC PU unit 3 | `POWER_LINE_FREQUENCY` | 0 off, 1 50 Hz, 2 60 Hz | status 3 | Captured | .8 |
| Contrast, saturation, sharpness, hue | UVC PU unit 3 | standard | 0–100, default 50 | `GET_CUR` | Captured | .8 |
| Mirror image | sel6 | `14 01 v` | 0/1 | status 19 | Stored | both |
| View and gimbal reversed (ceiling mount) | V3 04 | `0x3f44` | `u32 4, u8 v` | — | Sent | both |

### Audio and device

| Function | Where | Command | Payload / values | Read back | Level | FW |
| --- | --- | --- | --- | --- | --- | --- |
| Audio mode | sel6 | `22 02 00 m` | 0 smart omni, 1 spatial, 2 directional, 4 dual-directional, 5 pure | status 40 = m << 3 | Stored | both |
| Audio input | V3 02 | `0x8942` | u8: 0 built-in, 3 OBSBOT wireless microphone | status 40 low bits | Sent | both |
| Disable microphone | sel6 | `1c 01 v` | 0 = microphone off, 1 = microphone on. **Restarts the camera**, see [hazards](hazards.md) | — | Captured | .8 |
| Status light | sel6 | `1a 01 b` | 0 off, 1–3 brightness | status 33, 45 | Stored | both |
| Direct phone connection | V3 02 | `0xd102` | u8 0/1 | — | Sent | both |
| Init after (re)connect | V3 04 / 02 | `0x3444` `[6, 0]`, then `0xad82` / `0xadc2` | what Center sends on connect | — | Captured | .8 |

### Identification (read only)

For read-only queries, **Stored** means replayed and answered.

| Function | Where | Command | Reply | Level | FW |
| --- | --- | --- | --- | --- | --- |
| UUID | get V3 0d | `0x1808` | 24 bytes | Captured | .8 |
| Serial number | get V3 0d | `0x18c8` | ASCII | Stored | .11 |
| Firmware version | get V3 0d | `0x0408` | first 4 bytes, reversed: `01 0b 05 06` = 6.5.11.1 | Stored | .11 |

## White balance

`0x2ac2` to receiver `0x02` takes seven u32:
`mode, kelvin, sub, b_gain, r_gain, shift_ba, shift_gm`.

| Field | Values |
| --- | --- |
| mode | 0 auto, `0xff` manual |
| kelvin | colour temperature |
| sub | 0 temperature, 1 red/blue gain |
| b_gain, r_gain | 0–255, 127 neutral |
| shift_ba, shift_gm | raw = (shift + 7) × 4, range 0–56, **28 = neutral** |

Read it with a GET without payload: `get 02 2a82` returns the same seven u32 (Stored). In
auto mode the camera ignores kelvin and gains, so to restore them, write them in manual mode
first and switch back to auto last.

The shift is stored in the camera. On our camera it was at -7 / -7 (raw 0 / 0) when OBSBOT
Center first showed it, and auto white balance had shown a green cast on Linux. After
setting it to neutral, auto white balance looked natural; we infer, but have not proven,
that the shift caused the cast. If yours is green, **save the current value first**:

```bash
python3 -I tools/t3raw.py get 02 2a82    # keep this output
python3 -I tools/t3raw.py set 02 2ac2 0000000094110000000000007f0000007f0000001c0000001c000000
```

The gain and shift fields have not been checked one by one from Linux.

## Auto zoom numbering

The values of `z` (1 full body, 2 upper body, …) are OBSBOT Center's auto zoom settings.
`obsbot-tiny3-linux` names the same byte as framing modes with other names (1 = upper body).

## AI parameters

`0x5444` sets and `0x5484` reads a parameter of the AI subsystem (receiver `0x04`):
set `u32 0, u32 id, u32 value`, get (flags `0x21`) `u32 0, u32 id`. Used above: 3 zone
tracking, 5 tracking speed (survives a power cycle), `0x12`–`0x16` zone settings (other value
types, see the table). Center also reads or writes ids 1, 2, 4, 8 and `0x0b`; their meaning
is unknown.

`0x0CC4`, the tracking-speed command of the Tiny 2, is accepted by the Tiny 3 Lite; we noticed
no effect (not tested systematically).
