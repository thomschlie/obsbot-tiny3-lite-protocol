# Contributing

The most useful thing is to confirm or correct a row in [docs/protocol.md](docs/protocol.md).

Please state in the pull request:

- camera model and USB ID
- firmware version
- what you sent (exact bytes)
- **how you observed the result**: frames, gimbal movement, by eye or ear, status block, GET
- what you restored afterwards

A row's level rises only with that information. Results from other models are welcome and
are noted as such; this table is about the Tiny 3 Lite.

Read [docs/hazards.md](docs/hazards.md) first.

## Do not include

Serial numbers or UUIDs, capture files, images or video from a camera, firmware files or
parts of them, decompiled vendor code, anything about the firmware update sequence, or
anything that writes to the upgrade receiver. `usbpcap.py` output and the replies to the
identification GETs contain your camera's serial number and UUID. A capture also contains
data from the serial port: read decoded output before you share any of it.

Commit with your GitHub noreply address: the check rejects other e-mail addresses.

Before pushing, run the check (it also runs on every pull request):

```bash
python3 -I tools/leak-check.py
git config core.hooksPath tools/hooks   # optional: run it before every push
```
