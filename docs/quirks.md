# Camera behaviour that matters to Linux tools

Observed with `uvcvideo` on Linux, firmware 6.5.8.14 unless noted.

- **USB 2.0 only** (480 Mbit/s, `bcdUSB 2.00`), also on a USB 3 port (checked on 6.5.11.1).
  Interfaces: UVC, USB audio, CDC ACM.
- **Formats:** MJPEG up to 3840×2160@30 and 1920×1080@120; YUYV up to 640×480@30. No H.264.
- **Garbage readback before the first write:** after plug-in, `GET_CUR` of several image
  controls can return values far outside their range (for example 952 for a 0–100 control).
  The picture is normal. A write makes the readback sane. It did not happen on every plug-in.
- **Human tracking needs a person in view.** Without one, the mode stays off although the
  command is accepted.
- **Desk mode** (`16 02 05 00`) was not accepted, and OBSBOT Center offers none for this model.
- **Auto sleep:** the firmware timer defaults to 120 s. A running video stream holds it off.
- **Starting a stream wakes** a sleeping camera.
- **guvcview** sets `power_line_frequency` to 60 Hz when it starts.
- **uvcvideo caches control values**, so V4L2 readback does not show what vendor commands
  changed.
- **Auto white balance** may look green because of a stored shift, see
  [white balance](protocol.md#white-balance).
