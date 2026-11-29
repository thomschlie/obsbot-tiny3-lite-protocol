# Status block

`GET_CUR` on extension unit 2, selector `0x06`, 60 bytes. Offsets are 0-based. OBSBOT
Center polls it about every 3.5 s. Reading it does not wake a sleeping camera. After a
command the block can lag by up to about 3 s.

```bash
python3 -I tools/t3raw.py status
```

A value that follows a command shows that the camera **stored** it, not that its behaviour
changed.

| Offset | Meaning | Values |
| --- | --- | --- |
| 0 | length? | `0x2e` |
| 1 | gesture: lock target | 0/1 |
| 2 | asleep | 0 awake, 1 asleep |
| 3 | anti-flicker | 0 off, 1 50 Hz, 2 60 Hz |
| 4 | zoom or crop amount: follows field of view and digital zoom, including the zoom of auto zoom while tracking | `00`, `06`, `0e` for wide, medium, narrow; `21` at 2× zoom |
| 6 | HDR | 0/1 |
| 7 | auto exposure mode | 0 global, 1 face |
| 9 | device state | 1 awake, 3 asleep |
| 10–11 | auto-sleep time, s16 LE | 120 default; negative = off |
| 13 | auto focus mode | 0 global, 1 face |
| 14 | auto focus | 0/1 |
| 15 | manual focus position | 0–100 |
| 16 | microphone during sleep (setting) | 0/1 |
| 17 | field of view | 0 wide, 1 medium, 2 narrow, 3 while zoomed in (digital zoom or auto zoom) |
| 19 | mirror image | 0/1 |
| 20 | voice-command language | 0 Chinese, 1 English |
| 21 | voice commands | bit n = command n of `15 02 n v` |
| 22 | voice zoom factor | 0–100 |
| 24 | tracking mode | 0 off, 2 human, 3 hand, 7 voice |
| 27 | sleep background | 0 black, 1, 2 |
| 28 | not understood | in human mode follows the auto zoom value; 2 in voice mode, 0 in hand mode |
| 29 | sleep background mirror | 0/1 |
| 33 | status light brightness | 0–3 |
| 34 | unknown | `0x10` seen after reconnect |
| 40 | audio | mode << 3, input in the low bits |
| 42 | auto zoom | as in `16 02 0f z` |
| 43 | not understood | changes on its own; toggled 0/1 in captures; rose from 1 to 4 over a replay session with several sleeps |
| 45 | status light on | 0/1 |
| 46 | sound flags | bit 0 sound-source assisted tracking, bit 1 voice range forward |

Bytes 4 and 17 were first read by us as AI detection; [tiny-control](https://github.com/Geoff-Ilmax/tiny-control)
had them right, and our captures and a replay on firmware 6.5.11.1 confirm it.
