# Garmin Atemos K5/KT15 GPS collar decoder for RTL-SDR

Nine bytes from a Garmin dog collar can tell you where it is, how much battery it reports, and when to expect its next update. There is a catch: the collar omits the high bits of both coordinates. Supply an approximate location, and the decoder resolves those bytes to a latitude and longitude you can plot.

**Live reception is collar-to-SDR.** The collar broadcasts its GPS position and status over VHF—the same broadcast a Garmin handheld receives. You can listen live with an RTL-SDR or replay a saved I/Q recording; the separate `handheld` command decodes handheld request bytes you supply offline.

## Decode a GPS position from nine bytes

Run this from the repository root with Python 3.10 or later—no extra packages or firmware downloads are required.

```sh
python3 -m atemos decode 4291a2c5678da001ef --reference -4 -16.4
```

| Field | Decoded value |
|---|---|
| Position | 4.025009° S, 16.400013° W |
| Battery estimate | 51–75% |
| Update interval | 10 seconds |
| Behavior | Moving or classifier unavailable |

## How position decoding works

The collar starts with 32-bit GPS coordinates in semicircle units. It drops the lowest eight bits of each coordinate, then transmits only 17 of the remaining latitude bits and 19 of the longitude bits. This preserves a fine grid (about 2.39 m per latitude step) while allowing multiple locations on Earth to share the same nine-byte report.

First, the decoder validates the ordinary position layout and its 10-bit checksum. For the sample above, the calculated and stored checksums both equal `0x1ef`. The two coordinate fields meet inside byte 3, where the top bit completes latitude and the lower seven bits begin longitude:

```python
b = bytes.fromhex("42 91 a2 c5 67 8d a0 01 ef")
lat_bits = (b[1] << 9) | (b[2] << 1) | (b[3] >> 7)          # 0x12345
lon_bits = ((b[3] & 0x7f) << 12) | (b[4] << 4) | (b[5] >> 4)  # 0x45678
step = 360 / 2**24
```

Multiplying by `step` gives 1.599991° and 6.099987°. Because the high bits were omitted, candidate latitudes repeat every **2.8125°** and candidate longitudes every **11.25°**. For the synthetic South Atlantic reference above, subtracting two periods on each axis yields **−4.025009°, −16.400013°**.

With `--reference`, the decoder picks the candidate closest to that point. If you omit `--reference`, the decoder still reports battery and update interval and leaves the coordinates empty. [Full bit layout and checksum walkthrough](docs/position.md)

## Listen to Atemos collars with an RTL-SDR

Start by piping a synthetic burst through the full radio receiver. The generator outputs the same unsigned 8-bit interleaved I/Q format as `rtl_sdr`.

```sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements-rx.txt
python -m examples.make_iq | python -m atemos listen -
```

This should print one JSON line containing `"channel_hz": 169437500` and `"payload_hex": "4291a2c5678da001ef"`. To listen to your own collar on the five-channel 169 MHz K profile, connect a VHF antenna and an RTL-SDR, install the `rtl_sdr` utility, and pipe `rtl_sdr` directly into the listener:

```sh
rtl_sdr -f 169400000 -s 250000 - | python -m atemos listen -
```

The listener searches all five channels in that passband and emits ordinary position/status reports as JSON lines. Pass `--reference LAT LON` with your approximate location to resolve full coordinates. To replay a raw CU8 recording, replace the final `-` with the filename and set `--center-hz` and `--sample-rate` to match the file. From Python, pass normalized complex I/Q samples to `StreamingDecoder.feed()` and call `flush()` at EOF. [Channel frequencies, modulation, and receiver design](docs/radio.md)

### Outside Europe: the US MURS channels

Those five 169 MHz channels are a European allocation. In the United States the equivalent Garmin collars — the DC 40, T 5 and TT 15 — use the five MURS channels at 151.820, 151.880, 151.940, 154.570 and 154.600 MHz instead, and the handheld picks one of them from the collar ID. `--band` retunes the receiver, and `bands` prints the tunings each plan needs:

```sh
python3 -m atemos bands --band us-murs --collar-id 23
rtl_sdr -f 151867500 -s 250000 - | python -m atemos listen - --band us-murs-low --stats
```

Retuning is the easy half. The preamble, sync byte, nine-byte body and checksum are still the Atemos 7.10 ones, no US collar firmware was analyzed, and no US capture has been decoded here—so silence is the expected first result, and `listen` warns about it. `--stats` separates "nothing transmitted" from "a burst I could not check", and `--phy` sweeps the other two firmware modem profiles. The MURS channels also span 2.78 MHz, wider than one RTL-SDR capture, which is why they split into `us-murs-low` and `us-murs-high`. [US MURS channels, capture planning, and what remains unverified](docs/us-murs.md)

## Inspect pairing and handheld requests offline

Each offline command below decodes a hex payload you supply: a pairing advertisement shows the slot, channel, and update rate a peer advertises; a handheld request shows what was asked; and a subsequent collar report shows what the collar actually reported. Live reception via `listen` outputs ordinary collar position/status reports.

| Inspect | Run from the repository root | Look for |
|---|---|---|
| Pairing advertisement | `python3 -m atemos pairing 005223100000f23c` | Channel index 2, slot 3, 10-second interval |
| Handheld request | `python3 -m atemos handheld 4203daa6` | Requested interval of 10 seconds |
| Collar software-version reply | `python3 -m atemos decode "$(python3 -m examples.version_report)"` | Version code 710 |

These offline decoders assume you already know the message type. To test this with real hardware, change the update interval on a paired Garmin handheld and watch both the reported interval and the spacing between successive position bursts.

Further reading: [Pairing and control field layouts](docs/pairing.md#pairing-and-control-field-layouts) · [Pairing transitions](docs/pairing.md#who-sends-what-during-pairing) · [Control reply transitions](docs/pairing.md#control-reply-state-transitions) · [Track and control credentials](docs/pairing.md#track-and-control-credentials) · [How a collar handles a control request](docs/pairing.md#from-a-handheld-selection-to-a-collar-action) · [Paired-handheld experiment](docs/exchanges.md) · [Request and reply formats](docs/sending-reference.md)

## Compatible collars and handhelds

| Model | Role | Compatibility evidence |
|---|---|---|
| Garmin Atemos **K5** and **KT15** collars | Live reception of the nine-byte position/status broadcast | Targets their shared firmware 7.10 **Atemos 2500** profile on its five 169 MHz channels. [Garmin K5/KT15 firmware](https://www8.garmin.com/support/download_details.jsp?id=11999) |
| Garmin Alpha **T 20K** and **TT 25K** collars | Candidates for live reception, unverified | Garmin lists both K-series collars as compatible with the Atemos 50 and 100 handhelds, but a model-identified capture is still needed to confirm that this decoder reads their position broadcasts. |
| Garmin Alpha **T 20** and **TT 25** collars (other regional versions) | Live decoding unverified | Both manuals list VHF ranges of 154.40–162.25 MHz and 169.40–169.475 MHz, with the upper band overlapping this receiver's five default channels. Active channels depend on region, and the manuals do not specify the packet format. [T 20 specifications](https://www8.garmin.com/manuals/webhelp/GUID-74035D64-33C8-4CC0-8053-23CB54692716/EN-US/GUID-436F95DA-B7C8-4AAD-AE07-BDC58BB735C2.html) · [TT 25 specifications](https://www8.garmin.com/manuals/webhelp/GUID-992E9C90-AE40-4ED4-B3C4-9D812BD4DF89/EN-US/GUID-436F95DA-B7C8-4AAD-AE07-BDC58BB735C2.html) |
| Garmin **T 5X** and **TT 15X** collars | Live decoding unverified | Garmin lists both for Alpha handhelds and groups them with K5X and KT15X under regulatory model A04556; neither has a model-identified decode in this project. [Garmin handheld compatibility chart](https://support.garmin.com/en-US/?faq=GnsraNXsZy31igfMg9mk99) · [Garmin EU declaration](https://static.garmin.com/pumac/Alpha%20T5X-TT15X_DoC-EU.pdf) |
| Garmin **Atemos 100** handheld | Offline decoding of handheld requests and control behavior | Firmware 3.30 was analyzed for its user interface and command encoder. [Garmin Atemos 100 firmware](https://www8.garmin.com/support/download_details.jsp?id=12003) |
| Garmin **Atemos 50** handheld | Offline pairing and registration reference | Firmware 3.30 independently corroborated share-code handling. [Garmin Atemos 50 firmware](https://www8.garmin.com/support/download_details.jsp?id=12001) |

**What was verified over the air?** The receiver has decoded collar-format position reports from a real off-air recording. Because the transmitting collars' exact models and firmware versions were unknown, per-model hardware verification for the K5 and KT15 remains open. [Capture evidence and firmware scope](docs/sources.md)

**What about other Garmin devices?** The **K5 X** and **KT15X** use the same European frequency range, but their packet format and compatibility with this decoder are unverified. The **Alpha 100** appears in the research only for comparison with a legacy handheld code format. Other models, firmware versions, and regional radio profiles have no established compatibility. The US **Astro/Alpha** collars (**DC 40**, **T 5**, **TT 15**) are now tunable through `--band us-murs`, but only their channel plan is documented; their packet format is unverified. [Listening on the US MURS channels](docs/us-murs.md) [Garmin X-series radio declaration](https://static.garmin.com/pumac/K5%20X-KT%2015X_DoC-EU.pdf) · [Research coverage](docs/research-coverage.md)

## Firmware evidence and examples

This reverse engineering is based on **Atemos K5/KT15 collar firmware 7.10** and **Atemos 100/50 handheld firmware 3.30**. Ordinary position telemetry was independently corroborated over the air, while pairing and control findings come from firmware analysis and offline tests. The repository includes synthetic packets, expected field values, and a tool to verify the CRC tables against a user-supplied copy of Garmin's firmware image. [Firmware versions, hashes, and verification](docs/sources.md)

```sh
python3 -m examples.read_exchanges
python3 -m examples.completion
python3 -m unittest discover -s tests -v
```

The first command decodes the bundled example payloads, the second steps through a collar's identification replies one transmit window at a time, and the test suite exercises the full I/Q receiver (requiring the dependencies from `requirements-rx.txt`). For deeper protocol work, see the [18-byte report layouts](reference/large-report-bytes.csv), [ANT and factory interfaces](docs/adjacent-interfaces.md), and [research coverage index](docs/research-coverage.md).
