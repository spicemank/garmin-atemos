# Listening on the US MURS channels

The channels this project started from are a European allocation. Garmin sells
the Atemos K5/KT15 system into Europe and Asia on five 12.5 kHz channels
between 169.4125 and 169.4625 MHz. In the United States the equivalent
products — the Astro with a DC 40 collar, and the Astro 320/Alpha 100 with a
T 5 or TT 15 — use the five MURS channels around 151 and 154 MHz instead. A
receiver parked on 169.4 MHz in Los Angeles will hear nothing, because nothing
sold there transmits in that window.

The receiver now takes its channel list and modem settings from
[`atemos/bands.py`](../atemos/bands.py), so the US plan is a flag:

```sh
rtl_sdr -f 151867500 -s 250000 - | python -m atemos listen - --band us-murs-low --stats
```

## What retuning buys, and what it does not

Retuning is the easy half. The frame and payload layer is still the one read
out of Atemos collar firmware 7.10: a 24-bit alternating preamble, an `0xA5`
sync byte, a nine-byte body, and a 10-bit application checksum, at 2,500
symbols/s with about ±1,116 Hz deviation. No US collar firmware was analyzed
for this project, and no US capture has been decoded with it. The DC 40 and
the T 5/TT 15 are a different product family on a different allocation; their
symbol rate, preamble length, sync word, body layout and checksum are all
unverified here.

So `--band us-murs-low` gives you a correctly tuned, correctly guarded
receiver pointed at the right frequencies — not a US decoder. The honest
expectation for a first run is silence, and `listen` says so on stderr. What
the band support does is remove the frequency as a variable, and give the
detector counters something real to look at.

## The MURS channel plan

Five channels, fixed by rule, with two different authorized bandwidths.
Garmin's handheld assigns a channel from the collar ID, ten IDs per channel,
so the ID shown on a paired handheld tells you which channel to tune.

| Channel | Authorized bandwidth | Garmin collar IDs | Band name here |
|---|---|---|---|
| 151.820 MHz | 11.25 kHz | 0–9 | `us-murs-low` |
| 151.880 MHz | 11.25 kHz | 10–19 | `us-murs-low` |
| 151.940 MHz | 11.25 kHz | 20–29 | `us-murs-low` |
| 154.570 MHz | 20 kHz | 30–39 | `us-murs-high` |
| 154.600 MHz | 20 kHz | 40–49 | `us-murs-high` |

```sh
python3 -m atemos bands --band us-murs --collar-id 23   # -> 151940000
```

Two caveats on the edges of this table. Garmin's own TT 15 specification sheet
gives a wider transmit range than the five MURS channels (one page lists
152–155 MHz, another 154.40–162.25 MHz plus 169.40–169.475 MHz), and Garmin
states that the usable frequencies vary by country. Reports of other
region-specific channels, such as 155.450 MHz, appear in user forums and are
not verified here. Separately, the Atemos 7.10 firmware's own channel table
contains 153.000 MHz entries for requested channels 5, 6 and 14; that is not a
MURS channel and no device has been seen using it, but it is available as the
`fw-153` band for completeness.

## One capture cannot cover MURS

The five channels span 2.78 MHz. With the 6 kHz guard the receiver keeps at
each passband edge, covering them in a single capture needs more than 2.79
Msample/s — above what an RTL-SDR delivers without dropping samples. The two
sub-bands each fit comfortably in 250 kS/s:

```sh
python3 -m atemos bands --band us-murs       # prints both captures with rtl_sdr lines
```

```
rtl_sdr -f 151867500 -s 250000 -   # 151.82 / 151.88 / 151.94
rtl_sdr -f 154585000 -s 250000 -   # 154.57 / 154.60
```

Those centers come from a planner that keeps every channel inside the passband
and at least 12.5 kHz away from the tuner's DC spike — the same trick the
European plan uses by sitting at 169.400 MHz with its channels above it.
Covering all five at once means either two dongles, or a wider front end
(`--sample-rate 3200000` plans a single capture at 153.210 MHz, if your
hardware really sustains it). Asking for the whole `us-murs` band inside one
250 kS/s capture is an error, not a silent partial search; tuning a center
that reaches only some channels prints which ones it skipped.

## Telling silence apart from a near miss

`--stats` prints the detector counters at EOF, and they answer different
questions:

| Counter | What a nonzero value means |
|---|---|
| `preamble_candidates` | Something with this preamble/sync pattern and enough amplitude was there |
| `checksum_rejected` | A burst was sliced but failed the nine-byte position layout or its checksum |
| `ambiguous_bursts` | Two demodulators produced different valid bodies, so the burst was dropped |
| `checksum_valid` | A frame survived every check |

All zero across a long recording means the preamble correlator never matched:
either nothing transmitted, or the US PHY differs from the Atemos one. In that
case sweep the other two firmware modem profiles, which differ in rate,
preamble length and sync byte:

```sh
for phy in ordinary alternate diagnostic; do
  python -m atemos listen capture.cu8 --band us-murs-low --center-hz 151867500 --phy "$phy" --stats
done
```

`preamble_candidates` climbing while `checksum_valid` stays at zero is the
more interesting outcome: the PHY matches and the body layout does not.

## One negative result on record

**10 December 2026, Los Angeles (34.0347 N, 118.4682 W), three RTL-SDR v5
dongles.** 95 minutes of VHF was analyzed across 22 captures: all five MURS
channels at the planner's centers and at the earlier 151.880 MHz center, plus
153.000 MHz and the European 169.4 MHz plan for contrast. Nothing decoded. No
MURS capture produced even a preamble candidate, and sweeping the `alternate`
and `diagnostic` modem profiles over the same recordings added nothing.

The result is worth recording only because the chain was shown to work. NOAA
weather radio on 162.550 MHz — a continuous transmitter 8 MHz above the MURS
block, through the same antennas and gain — stood 13.9, 18.7 and 21.3 dB above
its neighbouring channels on the three radios. Every MURS channel sat within
about a decibel of its neighbours, which is what an empty channel looks like.

Two details for anyone repeating this. The one run that detected anything was
the European capture on the ADS-B antenna: four preamble candidates, all
rejected at the checksum, scattered across four different channels, with survey
peaks uniform across all five channels to within 0.3 dB — a broadband impulse,
not a 2.5 kHz-wide burst. And the single `[R82XX] PLL not locked!` line that
`rtl_sdr` prints on every run also appears at 1090 MHz, where those dongles
decode ADS-B daily; it is an initialization artifact, not a failed tune.

What this does not rule out: a US collar using a packet format that shares none
of the Atemos preamble, a collar out of range or switched off, and reduced
sensitivity from antennas cut for 1090 and 915 MHz.

## Adding a US format once you have a capture

Before writing code, look at a burst. Record a known collar on its ID's
channel, open the file in a waterfall or in Inspectrum, and measure the
symbol rate, deviation, preamble length and sync word off the screen. Then:

1. Add a `Phy` entry to `PHYS` in [`atemos/bands.py`](../atemos/bands.py) with
   those measurements, its filter cutoffs, minimum peak spacing and accepted
   tone separation. The receiver reads its whole frame geometry from there.
2. If the body is not the nine-byte Atemos position layout, add a validator
   alongside `position_candidate` in
   [`atemos/protocol.py`](../atemos/protocol.py). The receiver accepts a body
   only when an independent discriminator and tone-energy slicer agree on it,
   so a weak validator shows up as `ambiguous_bursts` rather than as a
   plausible wrong position.
3. Record what the capture was, which model and firmware produced it, and what
   stayed unverified, the way [docs/sources.md](sources.md) does. The value of
   this repository is that the claims are separable from the guesses.

## Receive only

Everything here is a receiver. MURS is a licence-free US service with its own
power and bandwidth limits, and an RTL-SDR cannot transmit at all. Listening to
your own collar, or to a signal you have permission to study, is the intended
use; nothing in this project should be pointed at someone else's animal or
used to spoof a collar.

## Sources

- [47 CFR § 95.2773 — MURS authorized bandwidths](https://www.ecfr.gov/current/title-47/chapter-I/subchapter-D/part-95/subpart-J/section-95.2773)
- [Astro 320 with DC 40 quick start manual (five MURS channels)](https://static.garmincdn.com/pumac/Astro_320_DC40_QSM_EN_US.pdf)
- [Garmin TT 15 dog collar specifications](https://www8.garmin.com/manuals/webhelp/alpha100tt15/EN-US/GUID-751CCED4-1EB6-4903-89CA-A0C40E545F2B.html)
- [Garmin VHF radio information for the Alpha 100/TT 15](https://www8.garmin.com/manuals/webhelp/alpha100tt15/EN-US/GUID-C2B0617A-8C81-49D0-B456-C6FFC68FEB84.html)
