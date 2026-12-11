"""Measure per-channel energy in a CU8 recording, with no protocol assumptions.

A silent `listen` run has two very different causes: nothing transmitted, or
something transmitted that the frame layer could not read. This answers the
first half. For each channel in a band it filters the channel to its own
baseband and reports the noise floor, the loudest short frame, and how many
frames stood above the floor — so "we heard nothing" can be stated as numbers
rather than as an absence of output.

    python3 tools/channel_survey.py capture.cu8 --band us-murs-low --center-hz 151867500

One caveat on reading the output: `peak_over_floor_db` finds bursts, because a
burst is loud against the channel's own median. A continuous emitter *is* the
channel's median, so it shows up as a raised `floor_dbfs` with almost no peak.
Compare a channel's floor against neighbouring channels to see those.
"""
import argparse
import json
import sys

import numpy as np
from scipy import signal

sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parents[1]))
from atemos.bands import BANDS, DEFAULT_BAND, resolve_band, resolve_phy  # noqa: E402


def frame_powers(iq, sos, offset_hz, sample_rate, frame_samples):
    """Power per short frame after shifting one channel to baseband."""
    n = np.arange(len(iq))
    shifted = iq * np.exp(-2j * np.pi * offset_hz * n / sample_rate)
    z = signal.sosfilt(sos, shifted)
    usable = len(z) - len(z) % frame_samples
    if usable < frame_samples:
        return np.empty(0)
    frames = z[:usable].reshape(-1, frame_samples)
    return np.mean(abs(frames) ** 2, axis=1)


def survey(stream, band, center_hz, sample_rate, frame_ms=20.0, block_s=5.0, limit_s=None,
           channels=None):
    band = resolve_band(band)
    phy = resolve_phy(band.phy)
    channels = tuple(band.channels if channels is None else map(int, channels))
    sos = signal.butter(6, phy.wide_cutoff_hz, fs=sample_rate, output="sos")
    frame_samples = int(round(frame_ms * sample_rate / 1000))
    block_samples = int(block_s * sample_rate) * 2
    collected = {c: [] for c in channels}
    samples = 0
    carry = b""
    while block := stream.read(block_samples):
        block = carry + block
        end = len(block) - len(block) % 2
        carry = block[end:]
        iq = ((np.frombuffer(block[:end], dtype=np.uint8).astype(np.float32) - 127.5) / 127.5
              ).view(np.complex64)
        samples += len(iq)
        for channel in channels:
            collected[channel].append(
                frame_powers(iq, sos, channel - center_hz, sample_rate, frame_samples))
        if limit_s is not None and samples >= limit_s * sample_rate:
            break
    report = dict(band=band.name, center_hz=center_hz, sample_rate=sample_rate,
                  seconds=samples / sample_rate, frame_ms=frame_ms, channels=[])
    for channel in channels:
        powers = np.concatenate(collected[channel]) if collected[channel] else np.empty(0)
        if not len(powers):
            continue
        floor = float(np.median(powers))
        decibels = 10 * np.log10(np.maximum(powers, 1e-30))
        floor_db = 10 * np.log10(max(floor, 1e-30))
        report["channels"].append(dict(
            channel_hz=channel, offset_hz=channel - center_hz, frames=len(powers),
            floor_dbfs=round(floor_db, 2),
            peak_dbfs=round(float(decibels.max()), 2),
            peak_over_floor_db=round(float(decibels.max()) - floor_db, 2),
            p99_over_floor_db=round(float(np.percentile(decibels, 99)) - floor_db, 2),
            frames_over_floor_6db=int(np.count_nonzero(decibels > floor_db + 6)),
            frames_over_floor_10db=int(np.count_nonzero(decibels > floor_db + 10)),
            on_dc_spike=abs(channel - center_hz) < 2000))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("file", help="raw CU8 recording, or - for stdin")
    parser.add_argument("--band", default=DEFAULT_BAND, choices=sorted(BANDS))
    parser.add_argument("--center-hz", type=int, required=True)
    parser.add_argument("--sample-rate", type=int, default=250000)
    parser.add_argument("--frame-ms", type=float, default=20.0,
                        help="integration window; a collar burst is about 42 ms")
    parser.add_argument("--channel-hz", type=int, action="append",
                        help="survey this channel instead of the band's (repeatable)")
    parser.add_argument("--limit-s", type=float, help="stop after this many seconds")
    args = parser.parse_args()
    source = sys.stdin.buffer if args.file == "-" else open(args.file, "rb")
    with source as stream:
        print(json.dumps(survey(stream, args.band, args.center_hz, args.sample_rate,
                                args.frame_ms, limit_s=args.limit_s,
                                channels=args.channel_hz), indent=2))


if __name__ == "__main__":
    main()
