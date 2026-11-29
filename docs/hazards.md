# Hazards

| Do not | Why |
| --- | --- |
| Send anything to receiver `0x0d` (upgrade) except the identification GETs | It is the firmware update subsystem. OBSBOT Center's "Export Log" also writes to it: in our virtual machine the camera then left USB and came back in MTP mode; replugging it brought the webcam back |
| Send commands that are not in [protocol](protocol.md), or GETs with a payload you do not understand | A GET with a payload can act like a set |
| Write presets or the initial (power-on) state | [tiny-control](https://github.com/Geoff-Ilmax/tiny-control) treats all these writes as potentially harmful. On a **Tiny 2**, while testing them, image values were zeroed in Desk mode and tracking was no longer confirmed, until presets and initial state were rebuilt in OBSBOT Center |
| Send `0x3e04` | The command tiny-control traces that damage to. Not tried by us on any model; OBSBOT Center itself sends it when saving preset settings |
| Expect the microphone switch `1c 01 v` to be harmless | The camera restarts and re-enumerates |
| Sweep command or selector ranges blindly | `obsbot-tiny3-linux` reports that a pass over all GET opcodes took a Tiny 2 off the bus |
| Test without saving the current value first | Many settings persist in the camera. `t3replay.py` restores what it can read back; tests without a read-back leave fixed values behind |

`t3raw.py` sends only an allowlist of documented frames and refuses the rest, including
preset save, delete and the microphone switch. It checks command, length and sub-id, **not
the values**: a wrong value can still change your camera.

These are cautions, not an invitation to test them.
