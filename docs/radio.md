# Radio and receive path

The ordinary K5/KT15 profile uses binary Gaussian FSK at 2,500 symbols/s with nominal deviation about ±1,116 Hz. The five physical channels in this profile are 169.4125, 169.4250, 169.4375, 169.4500, and 169.4625 MHz. A 250 kS/s complex recording centered on 169.400 MHz covers all five while keeping their centers away from the receiver's DC spike. With a single known channel, add `--channel-hz` to limit the search. A different regional model can use different radio settings, so the channel list, modem profile and filter cutoffs are table-driven: `--band` and `--phy` select them, and `python3 -m atemos bands` prints each plan with the captures it needs. [Channel plans and PHY profiles](../atemos/bands.py)

| On-air section | Ordinary position burst |
|---|---|
| Preamble | 24 alternating bits, first bit 1 |
| Sync | 0xA5, MSB first |
| Body | 9 bytes, MSB first |
| Nominal duration through body end | 104 symbols, 41.6 ms |

The Si446x FIFO carries the body bytes directly. In this profile the application supplies the checksum. The modem disables whitening and Manchester coding. The scheduler programs the expected byte count for each window, so the first body byte is already application data. The post-data ramp can leave a short apparent tail outside the checksum.

## Why bursts repeat

A 2.5-second cycle has 20 slots of 125 ms each. Each slot contains a 50 ms window followed by a 75 ms window. Ordinary collar telemetry uses the second window of its slot. The five interval settings correspond to 1, 2, 4, 12 and 48 cycles. The channel and slot help separate streams. Either can change, and a one-byte address can repeat across devices.

## How the listener finds a frame

1. Shift each requested channel to baseband, low-pass filter, and decimate a copy for burst detection.
2. Correlate instantaneous frequency against the preamble and sync, then estimate the symbol phase and tone spacing from that known pattern.
3. Slice the body using averaged frequency and an independent two-tone energy detector. Keep an unmodified candidate when its checksum and position layout agree. Competing valid bodies for a burst are discarded.
4. Deduplicate overlapping processing windows, decode the status, and optionally resolve the coordinate residues near a supplied reference.

Neither expected positions nor a list of known transmissions enters detection. A weak, clipped or off-frequency burst can be missed. A 10-bit checksum offers limited discrimination in noise. Multiple consistent receptions and a comparison with your handheld are more informative than a single plotted point.

## Other profiles in the image

| Firmware profile | `--phy` | Rate | Preamble | Chronological sync | Nominal deviation |
|---|---|---:|---:|---|---:|
| Ordinary, decoded off air | `ordinary` | 2,500 symbols/s | 24 bits | A5 | ±1,116 Hz |
| Alternate, static evidence | `alternate` | 4,000 symbols/s | 40 bits | 5A | ±1,116 Hz |
| Diagnostic, static evidence | `diagnostic` | 1,500 symbols/s | 24 bits | B4 | ±3,000 Hz |

The listener can be pointed at any of the three; the frame geometry, filter cutoffs and accepted tone separation follow the selected profile. Only the ordinary profile has an off-air decode behind it. The diagnostic sync property stores 2D with the opposite bit orientation. The large-message window setting selects a body family independently of modem profile.

## Regional channel plans

| Band | Channels | Status |
|---|---|---|
| `eu-169` | 169.4125–169.4625 MHz, five 12.5 kHz channels | Position reports decoded from an off-air recording |
| `us-murs` | 151.820/151.880/151.940/154.570/154.600 MHz | Channel plan documented by Garmin for Astro/Alpha collars; packet format unverified |
| `us-murs-low`, `us-murs-high` | The MURS plan split into one-capture groups | As above |
| `fw-153` | 153.000 MHz | Firmware channel-table entry for requested channels 5, 6 and 14; no device or emission observed |

The US entries exist because the frame layer never depended on a frequency, not because a US collar has been decoded. The five MURS channels span 2.78 MHz, which no single RTL-SDR capture covers at the guard this receiver keeps, so they are also exposed as two groups that each fit 250 kS/s. [How to use the US plan, and what it does not give you](us-murs.md)
