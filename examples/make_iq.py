"""Write a synthetic CU8 test recording to stdout (250 kS/s, center 169.400 MHz).

``--band`` generates the same burst on another channel plan, which is how the
US MURS path is exercised without hardware: the modulation is the Atemos one,
only the tuning changes.
"""
import argparse
import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d

from atemos.bands import plan_captures, resolve_band, resolve_phy


def fixture(body, *, include_burst=True, sample_rate=250000, offset_hz=37500,
            phy="ordinary", deviation_hz=1116):
    """Return CU8 bytes holding one burst at ``offset_hz`` from the capture center.

    ``deviation_hz`` rounds the firmware's 1115.8 Hz; the receiver tolerates it.
    """
    phy = resolve_phy(phy)
    rng = np.random.default_rng(7)
    size = int(.8 * sample_rate)
    iq = .003 * (rng.normal(size=size) + 1j * rng.normal(size=size))
    if include_burst:
        # Put the burst across the receiver's first processing-window boundary.
        pattern = phy.preamble_sync_bits + "".join(format(octet, "08b") for octet in body)
        samples_per_symbol = int(round(sample_rate / phy.symbol_rate))
        symbols = np.repeat(np.array([int(b) * 2 - 1 for b in pattern], dtype=float),
                            samples_per_symbol)
        frequency = offset_hz + deviation_hz * gaussian_filter1d(
            symbols, .24 * samples_per_symbol, mode="nearest")
        phase = np.cumsum(2 * np.pi * frequency / sample_rate)
        start = int(.58 * sample_rate)
        iq[start:start + len(symbols)] += .35 * np.exp(1j * phase)
    components = iq.astype(np.complex64).view(np.float32)
    return np.rint(127.5 + 127.5 * components).clip(0, 255).astype(np.uint8).tobytes()


def band_fixture(body, band="eu-169", sample_rate=250000, channel_index=0, **kwargs):
    """Place the burst on one channel of a band, returning the bytes and the tuning."""
    band = resolve_band(band)
    channel = band.channels[channel_index]
    capture = next(plan for plan in plan_captures(band, sample_rate) if channel in plan["channels"])
    return (fixture(body, sample_rate=sample_rate, offset_hz=channel - capture["center_hz"],
                    phy=band.phy, **kwargs),
            dict(center_hz=capture["center_hz"], channel_hz=channel, band=band.name))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--band", default="eu-169")
    parser.add_argument("--sample-rate", type=int, default=250000)
    parser.add_argument("--channel-index", type=int, default=2,
                        help="index into the band's channel list")
    args = parser.parse_args()
    body = bytes.fromhex(Path(__file__).with_name("position.hex").read_text())
    data, tuning = band_fixture(body, args.band, args.sample_rate, args.channel_index)
    print(f"{tuning['band']}: burst on {tuning['channel_hz']} Hz, "
          f"capture centered on {tuning['center_hz']} Hz", file=sys.stderr)
    sys.stdout.buffer.write(data)


if __name__ == "__main__":
    main()
