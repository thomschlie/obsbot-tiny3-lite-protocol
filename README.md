# OBSBOT Tiny 3 Lite — USB control protocol

How [OBSBOT Center](https://www.obsbot.com/) controls the **OBSBOT Tiny 3 Lite** webcam
(USB `3564:ff04`) over USB, recorded from its traffic and replayed from Linux. For developers
of Linux camera tools.

Unofficial. Not affiliated with or endorsed by OBSBOT / Remo Tech. Use at your own risk, and
read [hazards](docs/hazards.md) before you send anything.

## Contents

| Document | What |
| --- | --- |
| [docs/protocol.md](docs/protocol.md) | Transports, frame format, command table |
| [docs/status-block.md](docs/status-block.md) | The 60-byte status block |
| [docs/hazards.md](docs/hazards.md) | What not to send, and why |
| [docs/quirks.md](docs/quirks.md) | Camera behaviour that matters to Linux tools |
| [docs/method.md](docs/method.md) | How the findings were made, so you can repeat or extend them |
| [tools/](tools) | `usbpcap.py`, `statusdiff.py`, `t3raw.py`, `t3replay.py` (Python, standard library only) |

## How far to trust a row

| Level | Meaning |
| --- | --- |
| **Effect** | Replayed from Linux, and the result seen in frames, gimbal movement or by a person |
| **Stored** | Replayed, and the status block or a GET reports the new value. This does **not** show that the camera behaves differently |
| **Sent** | Replayed and accepted, with no way to read it back |
| **Captured** | Seen in OBSBOT Center's traffic only |

Tested with camera firmware **6.5.8.14** and **6.5.11.1** (`bcdDevice 0510` during the
captures) and **OBSBOT Center 2.0.16.433** for Windows. Newer versions exist and may differ.
Captures were made on 2026-11-23 with one camera.

## Not published

We hold more material than is here: the decoded captures, and the firmware update sequence
as OBSBOT Center performs it, which we captured the way [docs/method.md](docs/method.md)
describes. Neither is published until we have checked the legal position under German law.

## Confirm or correct

Confirmations and corrections are welcome, also from other OBSBOT models: see
[CONTRIBUTING.md](CONTRIBUTING.md).

## Related work and credits

- [joshualambert/obsbot-tiny3-linux](https://github.com/joshualambert/obsbot-tiny3-linux)
  (Josh Lambert, MIT): the groundwork. The extension unit, V3 frame format and CRC, receiver
  ids, sleep/wake, several selector-6 TLVs and status bytes, the identification GETs and the
  warning about blind GET sweeps come from it. It cites
  [Tiny4Linux](https://github.com/OpenFoxes/Tiny4Linux),
  [lxman/obsbot-mcp](https://github.com/lxman/obsbot-mcp) and
  [meet4k](https://github.com/samliddicott/meet4k).
- [Geoff-Ilmax/tiny-control](https://github.com/Geoff-Ilmax/tiny-control) (MIT): a fork of
  the above with Tiny 2 and Tiny 3 support; source of the preset and `0x3E04` warnings, of
  the reading of status bytes 4 and 17, and of per-preset record decodes.
- [brendanwelsh/obsbot-tiny3-protocol](https://github.com/brendanwelsh/obsbot-tiny3-protocol)
  (MIT): notes on the Tiny 3.

The work was done with [Claude Code](https://claude.com/claude-code), see
[docs/method.md](docs/method.md).

## License

MIT, see [LICENSE](LICENSE).
