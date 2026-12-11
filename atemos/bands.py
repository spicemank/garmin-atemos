"""Regional channel plans, PHY profiles, and capture planning.

The frame layer in :mod:`atemos.protocol` came from Atemos K5/KT15 firmware
7.10, whose channel table is European. Nothing in that layer is tied to a
frequency, so the receiver takes its channel list and modem settings from the
tables here. Only ``eu-169`` with the ``ordinary`` PHY has an over-the-air
decode behind it; every other entry is a documented or firmware-visible channel
plan whose packet format is unverified. See docs/us-murs.md.
"""
from dataclasses import dataclass

# Keep each channel this far inside the sampled passband edge, and this far
# away from the tuner's DC spike.
GUARD_HZ = 6000
DC_AVOID_HZ = 12500
TUNE_GRID_HZ = 2500


@dataclass(frozen=True)
class Phy:
    """One firmware modem profile, as recorded in reference/radio-profiles.json.

    ``wide_cutoff_hz`` filters the full-rate channel copy ahead of the
    discriminator; ``narrow_cutoff_hz`` smooths the instantaneous frequency.
    ``peak_distance_s`` is the minimum spacing between detection peaks, about
    half the preamble-through-body airtime. ``separation_hz`` bounds the
    accepted tone spacing, nominally twice the deviation.
    """
    name: str
    mode: int
    symbol_rate: float
    deviation_hz: float
    sync_byte: int
    preamble_bits: int
    wide_cutoff_hz: float
    narrow_cutoff_hz: float
    peak_distance_s: float
    separation_hz: tuple
    evidence: str
    body_bytes: int = 9
    tail_bits: int = 6

    @property
    def preamble_sync_bits(self):
        return "10" * (self.preamble_bits // 2) + format(self.sync_byte, "08b")

    @property
    def header_bits(self):
        return self.preamble_bits + 8

    @property
    def frame_bits(self):
        return self.header_bits + self.body_bytes * 8 + self.tail_bits


PHYS = {
    phy.name: phy for phy in (
        Phy("ordinary", 1, 2500.0, 1115.7989501953125, 0xA5, 24, 4000, 3500, .022,
            (1200, 3500), "Decoded from an off-air K5/KT15-format recording"),
        Phy("alternate", 2, 4000.0, 1115.7989501953125, 0x5A, 40, 6000, 5250, .0159,
            (1200, 3500), "Static firmware evidence only; never observed on air"),
        Phy("diagnostic", 0, 1500.0, 3000.2593994140625, 0xB4, 24, 7500, 6500, .0367,
            (3200, 9400), "Static firmware evidence only; never observed on air"),
    )
}

CHANNELS = (169412500, 169425000, 169437500, 169450000, 169462500)
MURS_CHANNELS = (151820000, 151880000, 151940000, 154570000, 154600000)

# Garmin's Astro 320/DC 40 quick start manual maps a collar ID to one of the
# five MURS channels, ten IDs per channel. A US capture can therefore be
# narrowed to one channel once the collar ID on the handheld is known.
MURS_ID_BLOCKS = tuple((channel, 10 * index, 10 * index + 9)
                       for index, channel in enumerate(MURS_CHANNELS))


@dataclass(frozen=True)
class Band:
    """A channel plan: what to tune, how wide each channel is, and what is known."""
    name: str
    channels: tuple
    default_center_hz: int
    channel_bandwidth_hz: tuple
    phy: str
    status: str
    summary: str

    @property
    def span_hz(self):
        return max(self.channels) - min(self.channels)


BANDS = {
    band.name: band for band in (
        Band("eu-169", CHANNELS, 169400000, (12500,) * 5, "ordinary",
             "position reports decoded from an off-air recording",
             "European/Asian Atemos K5/KT15 plan: five 12.5 kHz channels, "
             "169.4125-169.4625 MHz, all inside one 250 kS/s capture."),
        Band("us-murs", MURS_CHANNELS, 153210000,
             (11250, 11250, 11250, 20000, 20000), "ordinary",
             "channel plan documented by Garmin; packet format unverified",
             "US MURS plan used by Garmin Astro/Alpha collars (DC 40, T 5, TT 15). "
             "The five channels span 2.78 MHz, so one 250 kS/s capture cannot "
             "reach them all; use us-murs-low and us-murs-high, or sample wider."),
        Band("us-murs-low", MURS_CHANNELS[:3], 151867500, (11250,) * 3, "ordinary",
             "channel plan documented by Garmin; packet format unverified",
             "The three narrowband MURS channels (151.82/151.88/151.94 MHz, "
             "11.25 kHz each) carrying Garmin collar IDs 0-29. Fits 250 kS/s."),
        Band("us-murs-high", MURS_CHANNELS[3:], 154585000, (20000,) * 2, "ordinary",
             "channel plan documented by Garmin; packet format unverified",
             "The two 20 kHz MURS channels (154.57/154.60 MHz) carrying Garmin "
             "collar IDs 30-49. Fits 250 kS/s."),
        Band("fw-153", (153000000,), 152950000, (12500,), "ordinary",
             "firmware channel-table entry only; no device or emission observed",
             "The 153.000 MHz entries that requested channels 5, 6 and 14 select "
             "in Atemos 7.10. Not a MURS channel and not a known product band."),
    )
}

DEFAULT_BAND = "eu-169"


def resolve_band(name):
    if isinstance(name, Band):
        return name
    try:
        return BANDS[name]
    except KeyError:
        raise ValueError(f"Unknown band {name!r}; choose from {', '.join(BANDS)}") from None


def resolve_phy(name):
    if isinstance(name, Phy):
        return name
    try:
        return PHYS[name]
    except KeyError:
        raise ValueError(f"Unknown PHY profile {name!r}; choose from {', '.join(PHYS)}") from None


def reach_hz(sample_rate, guard_hz=GUARD_HZ):
    """Largest usable offset from the tuned center at this sample rate."""
    return sample_rate / 2 - guard_hz


def in_passband(channels, center_hz, sample_rate, guard_hz=GUARD_HZ):
    """Split channels into those the capture reaches and those it misses."""
    limit = reach_hz(sample_rate, guard_hz)
    inside = tuple(c for c in channels if abs(c - center_hz) < limit)
    return inside, tuple(c for c in channels if abs(c - center_hz) >= limit)


def suggest_center_hz(channels, sample_rate, guard_hz=GUARD_HZ):
    """Pick a tuning that reaches every channel and keeps all of them off DC.

    Returns ``None`` when the channels cannot share one capture. Centers are
    searched on a 2.5 kHz grid; among valid tunings this keeps the channels as
    close to the middle of the passband as possible.
    """
    channels = sorted(channels)
    limit = reach_hz(sample_rate, guard_hz)
    if limit <= 0:
        return None
    midpoint = (channels[0] + channels[-1]) / 2
    low = int((channels[-1] - limit) // TUNE_GRID_HZ + 1) * TUNE_GRID_HZ
    high = int((channels[0] + limit) // TUNE_GRID_HZ) * TUNE_GRID_HZ
    best = None
    for center in range(low, high + 1, TUNE_GRID_HZ):
        offsets = [abs(c - center) for c in channels]
        if min(offsets) < DC_AVOID_HZ or max(offsets) >= limit:
            continue
        key = (max(offsets), abs(center - midpoint), center)
        if best is None or key < best[0]:
            best = (key, center)
    return None if best is None else best[1]


def plan_captures(band, sample_rate, center_hz=None, guard_hz=GUARD_HZ):
    """Group a band's channels into the captures needed to cover them.

    One group per tuning, in frequency order. When the band's own default
    center already reaches every channel, that center is used unchanged.
    """
    band = resolve_band(band)
    sample_rate = int(sample_rate)
    if center_hz is not None:
        inside, _ = in_passband(band.channels, center_hz, sample_rate, guard_hz)
        groups = [(int(center_hz), inside)] if inside else []
    elif not in_passband(band.channels, band.default_center_hz, sample_rate, guard_hz)[1]:
        groups = [(band.default_center_hz, band.channels)]
    else:
        groups, pending = [], []
        for channel in sorted(band.channels):
            if pending and suggest_center_hz(pending + [channel], sample_rate, guard_hz) is None:
                groups.append((suggest_center_hz(pending, sample_rate, guard_hz), tuple(pending)))
                pending = []
            pending.append(channel)
        if pending:
            groups.append((suggest_center_hz(pending, sample_rate, guard_hz), tuple(pending)))
    return [dict(center_hz=center, channels=list(channels), sample_rate=sample_rate,
                 rtl_sdr=f"rtl_sdr -f {center} -s {sample_rate} -",
                 listen_args=" ".join([f"--band {band.name}", f"--center-hz {center}",
                                       f"--sample-rate {sample_rate}"]))
            for center, channels in groups if center is not None]


def murs_channel_for_collar_id(collar_id):
    """Return the MURS channel Garmin's handheld assigns to a collar ID."""
    collar_id = int(collar_id)
    for channel, low, high in MURS_ID_BLOCKS:
        if low <= collar_id <= high:
            return channel
    raise ValueError("Garmin documents collar IDs 0-49 for the five MURS channels")


def describe_band(band, sample_rate=250000):
    band = resolve_band(band)
    return dict(band=band.name, status=band.status, summary=band.summary,
                phy=band.phy, channels=list(band.channels),
                channel_bandwidth_hz=list(band.channel_bandwidth_hz),
                span_hz=band.span_hz, default_center_hz=band.default_center_hz,
                captures=plan_captures(band, sample_rate))
