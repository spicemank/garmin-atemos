# Radio and receive path

The ordinary K5/KT15 profile uses binary Gaussian FSK at 2,500 symbols/s with nominal deviation about ±1,116 Hz. The five physical channels in this profile are 169.4125, 169.4250, 169.4375, 169.4500, and 169.4625 MHz. A 250 kS/s complex recording centered on 169.400 MHz covers all five while keeping their centers away from the receiver's DC spike. With a single known channel, add `--channel-hz` to limit the search. A different regional model can use different radio settings.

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

| Firmware profile | Rate | Preamble | Chronological sync | Nominal deviation |
|---|---:|---:|---|---:|
| Ordinary, supported by listener | 2,500 symbols/s | 24 bits | A5 | ±1,116 Hz |
| Alternate, static evidence | 4,000 symbols/s | 40 bits | 5A | ±1,116 Hz |
| Diagnostic, static evidence | 1,500 symbols/s | 24 bits | B4 | ±3,000 Hz |

The diagnostic sync property stores 2D with the opposite bit orientation. The large-message window setting selects a body family independently of modem profile. Additional 153 MHz entries exist in the firmware channel table. Device availability and over-the-air behavior for those entries remain unverified.
