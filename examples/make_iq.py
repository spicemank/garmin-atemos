"""Write a synthetic CU8 test recording to stdout (250 kS/s, center 169.400 MHz)."""
import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter1d


def fixture(body, *, include_burst=True):
    rng = np.random.default_rng(7)
    size = 200000
    iq = .003 * (rng.normal(size=size) + 1j * rng.normal(size=size))
    if include_burst:
        # Put the burst across the receiver's first processing-window boundary.
        bits = np.unpackbits(np.frombuffer(bytes.fromhex("aaaaaaa5") + body, dtype=np.uint8))
        symbols = np.repeat(2 * bits.astype(float) - 1, 100)
        offset = 37500  # third channel relative to the recording center
        frequency = offset + 1116 * gaussian_filter1d(symbols, 24, mode="nearest")
        phase = np.cumsum(2 * np.pi * frequency / 250000)
        start = 145000
        iq[start:start + len(symbols)] += .35 * np.exp(1j * phase)
    components = iq.astype(np.complex64).view(np.float32)
    return np.rint(127.5 + 127.5 * components).clip(0, 255).astype(np.uint8).tobytes()


if __name__ == "__main__":
    body = bytes.fromhex(Path(__file__).with_name("position.hex").read_text())
    sys.stdout.buffer.write(fixture(body))
