# Method

## Setup

- Windows 11 in a virtual machine (KVM/libvirt), the camera passed through as a USB host
  device. OBSBOT Center in the guest, with internet access blocked so that neither the app
  nor the camera updates by itself.
- [USBPcap](https://desowin.org/usbpcap/) in the Windows guest, capturing the camera's
  device on its root hub.
- A Linux virtual machine for replaying, with the same camera passed through. The camera is
  in one machine at a time.

## Recording

1. Start a capture, in our case:
   `USBPcapCMD.exe -d \\.\USBPcap1 --devices 2 -o C:\captures\name.pcap` (interface and
   device number depend on your machine).
2. Change **one** control in OBSBOT Center.
3. Write down the UTC time and what was clicked.
4. Repeat with each value of the control, including the way back.
5. Stop and decode.

One click per logged step is what makes a frame attributable: OBSBOT Center polls all the
time, and without the log the writes are hard to tell apart.

Things that cost time: OBSBOT Center opens modal notices that swallow clicks, the mouse
wheel changes a slider under the pointer while scrolling, and hiding a row shifts all
controls below it.

## Decoding

```bash
python3 -I tools/usbpcap.py capture.pcap > decoded.txt   # extension unit and serial traffic
python3 -I tools/statusdiff.py decoded.txt               # which status bytes changed, and when
```

USBPcap's default snapshot length cuts large bulk transfers; control transfers are complete.

## Replaying

```bash
python3 -I tools/t3raw.py status                               # status block
python3 -I tools/t3raw.py get 04 5484 0000000005000000         # read the tracking speed
python3 -I tools/t3raw.py set 04 5444 000000000500000003000000 # set it to fast
python3 -I tools/t3raw.py sel6 010101                          # HDR on
python3 -I tools/t3replay.py HDR                               # set, read back, restore
python3 -I tools/t3replay.py --all                             # all tests with a read-back
```

Decoded captures may drop trailing zeros; `t3raw.py` pads them.

Judge a result by something your own tool does not control: the raw status block, a GET, or
the picture. A command the camera accepts is not a command that works.

To check a firmware update or another event in which the camera re-enumerates, capture all
devices on the root hub with a large buffer, and have the host re-attach the camera to the
virtual machine each time it reappears.

## Rules we follow

- Write only what OBSBOT Center was seen to send. Exceptions: tracking speed 1, desk mode
  and `0x0CC4`, which come from earlier projects.
- Nothing written to the upgrade receiver `0x0d`.
- Read the current value first and restore it.
- No blind sweeps.

## AI assistance

The work was done with [Claude Code](https://claude.com/claude-code). Claude drove OBSBOT
Center's controls in the virtual machine, logged the steps, decoded the captures, wrote the
tools and replayed the commands; observations that need eyes or ears on the camera were made
by a person. Judge each row by its level, not by who produced it.
