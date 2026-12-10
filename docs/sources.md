# Sources and reproducibility

## Software inspected

These hashes identify the exact vendor update files used during the reconstruction. The reader runs with Python and needs no copy of Garmin software.

| Device / role | Release | Image | Bytes | SHA-256 |
|---|---|---|---:|---|
| Atemos K5/KT15, main radio and position evidence | [7.10](https://www8.garmin.com/support/download_details.jsp?id=11999) | [AtemosK5_KT15_710.rgn](https://download.garmin.com/software/AtemosK5_KT15_710.rgn) | 728922 | `43d4e7c98c001d8ed8ad85cf2139688998d69a02ec473fa070101e208ccd1463` |
| Atemos 100, user interface and command encoder | [3.30](https://www8.garmin.com/support/download_details.jsp?id=12003) | [Atemos100_330.gcd](https://download.garmin.com/software/Atemos100_330.gcd) | 10051768 | `388af27e494f91b90042969dc324049e7048569a28aaed341344861f1838b8d2` |
| Atemos 50, handheld cross-check | [3.30](https://www8.garmin.com/support/download_details.jsp?id=12001) | [Atemos50_330.gcd](https://download.garmin.com/software/Atemos50_330.gcd) | 8782084 | `206be08657d5b55e7f947bb10860d4d4c90a7384aef27ca8f7282bbc7afe2b4a` |
| Alpha 100, comparison of the legacy handheld helper only | [8.60](https://www8.garmin.com/support/download_details.jsp?id=5793) | [Alpha100_860.gcd](https://download.garmin.com/software/Alpha100_860.gcd) | 10066360 | `38447039558ef76d0ef58f52356d37c0aae3c128ecf9624d13c82bdb1199d48d` |

The handheld GCDs contain length-delimited records. Concatenating the data portions of the region 701 records reconstructs the main handheld image. Startup vectors support an inferred load base of 0x50000. The collar has a different container. Its 522240-byte application begins at file offset 0x3275a with inferred load base 0xb0028000.

## How the reconstruction was made

Host-side Python scripts used Capstone 5.0.9 to inspect ARM and Thumb code, follow constructor and parser calls, and recover radio properties from the initialization data. The Si446x property meanings were checked against Silicon Labs' generated API reference. The standalone listener uses NumPy and SciPy for filtering, resampling, correlation and symbol decisions. The protocol and CRC code uses the Python standard library. The live example uses Osmocom's rtl-sdr as its I/Q source. [Capstone](https://www.capstone-engine.org/) · [EZRadioPRO generated API reference, mirrored](https://motla.github.io/EZRadioPRO_REVC2/Si4463/revC2A/index_ezradiopro.html) · [rtl-sdr](https://osmocom.org/projects/rtl-sdr/wiki)

| Collar 7.10 runtime address | What to inspect |
|---|---|
| 0xb0089774 | Pending-state dispatch chooses ordinary position or an extended response |
| 0xb008faa4 | Position constructor, field packing and checksum call |
| 0xb008fa64 / 0xb009da04 | Position checksum routine / 256-entry little-endian lookup table |
| 0xb007e89c | Loader for the Si446x profile records |
| 0xb006ee1c / 0xb006e498 | Slot and within-slot window calculation |
| 0xb0096650 | Local TX completion advances the pending reply sequence |
| 0xb0090b84 / 0xb009114c | Large-report construction / parsing |

For these collar addresses, subtract 0xb0028000 and add 0x3275a to obtain the offset in the published file. For example, the checksum table starts at 0xa815e. To reproduce an independent check on the sample, pass your own copy of the exact 7.10 image to the following reader. It checks the SHA-256, all 1,024 entries across four CRC tables, and the seven-byte TX completion switch. It then verifies the synthetic envelopes with the tables read from the image.

```sh
python3 tools/verify_firmware.py AtemosK5_KT15_710.rgn
```

The position checksum is `0x1ef`.

## What has been tested

- **Firmware.** Image hashes, the ordinary position packing, checksum, state transitions and matching handheld semantics are grounded in the versions above. Hashes identify the files. They do not establish which firmware a particular over-the-air sender ran.
- **Reception.** The standalone streaming decoder was replayed against a withheld I/Q recording. It emitted 72 candidate bursts. Of those, 70 matched a separate, 74-observation offline analysis by body, channel and time. The two additional singletons lack that independent match. Packet counts measure bursts, not animals or verified GPS fixes.
- **Public reproduction.** The position body, extended version, large product report and generated baseband use synthetic inputs. They exercise field packing, alias selection, integrity checks and demodulation without releasing a track, device ID or recording from the field.
- **Sending.** Firmware evidence establishes message construction and dispatch. The version-reply example reproduces the constructor offline. On-device command acceptance, timing under interference and hardware effects were not tested in this reconstruction.
