"""Bounded-latency streaming FSK receiver for the firmware-matched Atemos2500 PHY.

No cadence, offline frame list, or expected geographic positions enter RF
detection or clock recovery. Independent discriminator/tone-energy hard
decisions are validated unchanged; ambiguous valid payloads are discarded.
"""
import time
import numpy as np
from scipy import ndimage, signal

from .protocol import CHANNELS, decode_position, position_candidate, validate_region

PREAMBLE_SYNC = "10" * 12 + "10100101"
EXPECTED = np.array([int(b) * 2 - 1 for b in PREAMBLE_SYNC], dtype=float)


def _interp(values, points):
    return np.interp(points, np.arange(len(values)), values)


def _tone_integrals(z, fs, frequency):
    shifted = z * np.exp(-2j * np.pi * frequency * np.arange(len(z)) / fs)
    return np.r_[0j, np.cumsum(shifted)]


def _tone_energy(cumulative, centers, width):
    lo, hi = centers - width / 2, centers + width / 2
    a = _interp(cumulative.real, hi) + 1j * _interp(cumulative.imag, hi)
    b = _interp(cumulative.real, lo) + 1j * _interp(cumulative.imag, lo)
    return abs(a - b) ** 2 / width ** 2


class StreamingDecoder:
    """Feed normalized complex IQ arrays; receive checksum-valid packet dicts.

    Feed may contain arbitrary chunk sizes, including single samples. A 0.6 s
    lookahead window and 0.15 s overlap cover complete frames at chunk seams.
    Typical output latency is <=0.6 s plus the caller's chunk duration.
    """
    def __init__(self, sample_rate, center_hz=169400000, channels=None,
                 reference=None, radius_km=None):
        self.sample_rate = float(sample_rate)
        if self.sample_rate < 100000:
            raise ValueError("At least 100 ksample/s complex IQ is required")
        self.center_hz = float(center_hz)
        self.channels = tuple(CHANNELS if channels is None else map(int, channels))
        if not self.channels or any(abs(c - self.center_hz) + 6000 >= self.sample_rate / 2 for c in self.channels):
            raise ValueError("Requested channel lies outside the sampled RF passband")
        self.reference = reference
        self.radius_km = None if radius_km is None else float(radius_km)
        validate_region(self.reference, self.radius_km)
        self._window = int(round(.6 * self.sample_rate))
        self._stride = int(round(.45 * self.sample_rate))
        self._buffer = np.empty(0, dtype=np.complex64)
        self._buffer_start = 0
        self._seen = []
        self._sos = signal.butter(6, 4000, fs=self.sample_rate, output="sos")
        self._decimation = max(1, int(self.sample_rate // 25000))
        self.stats = dict(samples=0, windows=0, preamble_candidates=0, checksum_valid=0,
                          checksum_rejected=0, ambiguous_bursts=0, duplicates=0,
                          position_candidates=0, processing_seconds=0.0)

    def feed(self, iq):
        values = np.asarray(iq, dtype=np.complex64).reshape(-1)
        if not np.isfinite(values).all():
            raise ValueError("IQ contains non-finite values")
        start = time.perf_counter()
        output = []
        # Bound internal memory even when a caller supplies an entire recording.
        for offset in range(0, len(values), self._window):
            piece = values[offset:offset + self._window]
            self.stats["samples"] += len(piece)
            self._buffer = np.concatenate((self._buffer, piece))
            while len(self._buffer) >= self._window:
                output.extend(self._process(self._buffer[:self._window], self._buffer_start))
                self._buffer = self._buffer[self._stride:]
                self._buffer_start += self._stride
        self.stats["processing_seconds"] += time.perf_counter() - start
        output.sort(key=lambda r: r["time_s"])
        return output

    def flush(self):
        """Process final retained samples at EOF; not needed for a continuous SDR."""
        if len(self._buffer) < int(.07 * self.sample_rate):
            return []
        result = self._process(self._buffer, self._buffer_start)
        self._buffer_start += len(self._buffer)
        self._buffer = np.empty(0, dtype=np.complex64)
        return sorted(result, key=lambda r: r["time_s"])

    def _process(self, iq, sample_base):
        self.stats["windows"] += 1
        n = np.arange(len(iq))
        result = []
        fs = self.sample_rate
        period = fs / 2500
        self._seen = [r for r in self._seen if sample_base / fs - r[0] < 2]
        for channel in self.channels:
            shifted = iq * np.exp(-2j * np.pi * (channel - self.center_hz) * n / fs)
            z = signal.sosfiltfilt(self._sos, shifted)
            narrow = signal.resample_poly(z, 1, self._decimation)
            detection_fs = fs / self._decimation
            freq = np.angle(narrow[1:] * narrow[:-1].conj()) * detection_fs / (2 * np.pi)
            smooth = ndimage.uniform_filter1d(freq, max(1, int(detection_fs / 2500 * .5)))
            # A known 32-symbol preamble+sync with balanced tones rejects CFO.
            symbol_offsets = np.round(np.arange(32) * detection_fs / 2500).astype(int)
            kernel = np.zeros(symbol_offsets[-1] + 1)
            kernel[symbol_offsets] = EXPECTED
            squares = np.zeros_like(kernel)
            squares[symbol_offsets] = 1
            numerator = signal.correlate(smooth, kernel, mode="valid", method="direct")
            total = signal.correlate(smooth * smooth, squares, mode="valid", method="direct")
            mean = signal.correlate(smooth, squares, mode="valid", method="direct") / 32
            denom = np.sqrt(np.maximum(32 * (total - 32 * mean * mean), 1e-12))
            scores = numerator / denom
            peaks, _ = signal.find_peaks(scores, height=.68, distance=int(.022 * detection_fs))
            if not len(peaks):
                continue
            inst = np.angle(z[1:] * z[:-1].conj()) * fs / (2 * np.pi)
            inst = signal.sosfiltfilt(signal.butter(3, 3500, fs=fs, output="sos"), inst)
            averaged = ndimage.uniform_filter1d(inst, max(1, int(period * .5)))
            amp = ndimage.uniform_filter1d(abs(z), max(1, int(fs * .0004)))
            baseline = float(np.median(amp)) + 1e-20
            for peak in peaks:
                center0 = peak * self._decimation
                preamble_start = center0 - period / 2
                if preamble_start < period or preamble_start + period * 112 > len(z) - period:
                    continue
                pre_amp = float(np.median(_interp(amp, preamble_start + (np.arange(32) + .5) * period)))
                if pre_amp / baseline < 1.5:
                    continue
                self.stats["preamble_candidates"] += 1
                nominal_time = (sample_base + preamble_start - 2 * period) / fs
                if any(c == channel and abs(t - nominal_time) < .015 for t, c in self._seen):
                    self.stats["duplicates"] += 1
                    continue
                valid = self._demodulate(z, averaged, preamble_start, period)
                if not valid:
                    self.stats["checksum_rejected"] += 1
                    continue
                payloads = {r["payload"] for r in valid}
                if len(payloads) > 1:
                    self.stats["ambiguous_bursts"] += 1
                    continue
                best = max(valid, key=lambda r: r["preamble_score"])
                physical_start = best["preamble_start"] - 2 * period
                timestamp = (sample_base + physical_start) / fs
                self._seen.append((timestamp, channel))
                decoded = decode_position(best["payload"], self.reference, self.radius_km)
                decoded.update(channel_hz=channel, sample_offset=int(round(sample_base + physical_start)),
                               time_s=timestamp, symbol_rate=2500.0,
                               rf_metrics={"preamble_score": best["preamble_score"],
                                           "detection_score": float(scores[peak]),
                                           "amplitude_over_baseline": pre_amp / baseline,
                                           "tone_separation_hz": best["separation"],
                                           "carrier_offset_hz": best["cfo"],
                                           "demodulators": sorted(r["method"] for r in valid)},
                               tail_bits=best["tail_bits"], zero_tail_observed=best["tail_bits"] == "000000")
                self.stats["checksum_valid"] += 1
                self.stats["position_candidates"] += decoded["latitude"] is not None
                result.append(decoded)
        return result

    def _demodulate(self, z, averaged, nominal, period):
        shifts = np.linspace(-.4, .4, 65) * period
        centers = nominal + shifts[:, None] + (np.arange(32) + .5) * period
        vals = _interp(averaged, centers)
        high = np.median(vals[:, EXPECTED > 0], axis=1)
        low = np.median(vals[:, EXPECTED < 0], axis=1)
        scales = np.maximum((high - low) / 2, 1)
        normalized = (vals - ((high + low) / 2)[:, None]) / scales[:, None]
        errors = np.sum((normalized > 0) != (EXPECTED > 0), axis=1)
        fit_scores = np.mean(np.minimum(normalized * EXPECTED, 1.2), axis=1)
        # Maximizing a separately normalized score at each phase can prefer a
        # transition (tiny tone separation) over symbol centers. The balanced
        # known preamble's raw correlation instead measures RF eye opening.
        eye_opening = np.mean(vals * EXPECTED, axis=1)
        best = int(np.argmax(np.where(errors == errors.min(), eye_opening, -np.inf)))
        separation = float(high[best] - low[best])
        if errors[best] or fit_scores[best] < .45 or not 1200 < separation < 3500:
            return []
        offset = nominal + shifts[best]
        values = _interp(averaged, offset + (np.arange(110) + .5) * period)
        midpoint = float((high[best] + low[best]) / 2)
        bits = values > midpoint
        output = []

        def candidate(bits, start, score, method):
            payload = np.packbits(bits[32:104]).tobytes()
            if position_candidate(payload):
                output.append(dict(payload=payload, preamble_start=float(start), preamble_score=float(score),
                                   separation=separation, cfo=midpoint, method=method,
                                   tail_bits="".join("1" if b else "0" for b in bits[104:110])))

        candidate(bits, offset, fit_scores[best], "averaged_frequency")
        # Independently fit a tone-energy slicer using only known preamble bits.
        c0 = _tone_integrals(z, self.sample_rate, float(low[best]))
        c1 = _tone_integrals(z, self.sample_rate, float(high[best]))
        e0 = _tone_energy(c0, centers, .65 * period)
        e1 = _tone_energy(c1, centers, .65 * period)
        soft = (e1 - e0) / np.maximum(e1 + e0, 1e-20)
        errors = np.sum((soft > 0) != (EXPECTED > 0), axis=1)
        scores = np.mean(soft * EXPECTED, axis=1)
        k = int(np.argmax(np.where(errors == errors.min(), scores, -np.inf)))
        if not errors[k] and scores[k] > .25:
            start = nominal + shifts[k]
            ats = start + (np.arange(110) + .5) * period
            p0, p1 = _tone_energy(c0, ats, .65 * period), _tone_energy(c1, ats, .65 * period)
            candidate(p1 > p0, start, scores[k], "tone_energy")
        return output
