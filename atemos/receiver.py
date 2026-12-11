"""Bounded-latency streaming FSK receiver for the firmware-matched Atemos PHY.

No cadence, offline frame list, or expected geographic positions enter RF
detection or clock recovery. Independent discriminator/tone-energy hard
decisions are validated unchanged; ambiguous valid payloads are discarded.

Channel list and modem settings come from :mod:`atemos.bands`, so the same
front end serves the European 169 MHz plan and the US MURS plan. The frame and
payload layer is the Atemos 7.10 one in either case; see docs/us-murs.md for
what that does and does not buy you outside Europe.
"""
import time
import numpy as np
from scipy import ndimage, signal

from .bands import DEFAULT_BAND, GUARD_HZ, plan_captures, resolve_band, resolve_phy
from .protocol import decode_position, position_candidate, validate_region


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

    ``band`` selects the channel plan and its default PHY profile and center
    frequency; ``phy`` overrides the modem profile. An explicit ``channels``
    list must lie inside the sampled passband. Band channels that do not are
    skipped and reported in ``skipped_channels``.
    """
    def __init__(self, sample_rate, center_hz=None, channels=None,
                 reference=None, radius_km=None, band=DEFAULT_BAND, phy=None):
        self.sample_rate = float(sample_rate)
        if self.sample_rate < 100000:
            raise ValueError("At least 100 ksample/s complex IQ is required")
        self.band = resolve_band(band)
        self.phy = resolve_phy(self.band.phy if phy is None else phy)
        if self.phy.wide_cutoff_hz >= self.sample_rate / 2:
            raise ValueError(f"The {self.phy.name} PHY needs more than "
                             f"{2 * self.phy.wide_cutoff_hz:.0f} sample/s")
        self.center_hz = float(self.band.default_center_hz if center_hz is None else center_hz)
        requested = tuple(self.band.channels if channels is None else map(int, channels))
        limit = self.sample_rate / 2 - GUARD_HZ
        reachable = tuple(c for c in requested if abs(c - self.center_hz) < limit)
        self.skipped_channels = tuple(c for c in requested if c not in reachable)
        if channels is not None and self.skipped_channels:
            raise ValueError("Requested channel lies outside the sampled RF passband")
        if not reachable:
            plan = plan_captures(self.band, self.sample_rate)
            hint = "; ".join(p["rtl_sdr"] for p in plan)
            raise ValueError(f"No {self.band.name} channel lies inside a {self.sample_rate:.0f} "
                             f"sample/s capture centered on {self.center_hz:.0f} Hz. Try: {hint}")
        self.channels = reachable
        self.reference = reference
        self.radius_km = None if radius_km is None else float(radius_km)
        validate_region(self.reference, self.radius_km)
        self._expected = np.array([int(b) * 2 - 1 for b in self.phy.preamble_sync_bits], dtype=float)
        self._header_bits = self.phy.header_bits
        self._body_bits = self.phy.body_bytes * 8
        self._window = int(round(.6 * self.sample_rate))
        self._stride = int(round(.45 * self.sample_rate))
        self._buffer = np.empty(0, dtype=np.complex64)
        self._buffer_start = 0
        self._seen = []
        self._sos = signal.butter(6, self.phy.wide_cutoff_hz, fs=self.sample_rate, output="sos")
        self._post_sos = signal.butter(3, self.phy.narrow_cutoff_hz, fs=self.sample_rate, output="sos")
        self._decimation = max(1, int(self.sample_rate // (10 * self.phy.symbol_rate)))
        self._detection_fs = self.sample_rate / self._decimation
        self._correlator = self._build_correlator()
        self.stats = dict(samples=0, windows=0, preamble_candidates=0, checksum_valid=0,
                          checksum_rejected=0, ambiguous_bursts=0, duplicates=0,
                          position_candidates=0, channels_searched=len(self.channels),
                          channels_skipped=len(self.skipped_channels), processing_seconds=0.0)

    def _build_correlator(self):
        """Known preamble+sync templates for the normalized-correlation detector."""
        count = len(self._expected)
        offsets = np.round(np.arange(count) * self._detection_fs / self.phy.symbol_rate).astype(int)
        kernel = np.zeros(offsets[-1] + 1)
        kernel[offsets] = self._expected
        squares = np.zeros_like(kernel)
        squares[offsets] = 1
        return kernel, squares, count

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
        rate = self.phy.symbol_rate
        period = fs / rate
        header = self._header_bits
        expected = self._expected
        kernel, squares, count = self._correlator
        detection_fs = self._detection_fs
        self._seen = [r for r in self._seen if sample_base / fs - r[0] < 2]
        for channel in self.channels:
            shifted = iq * np.exp(-2j * np.pi * (channel - self.center_hz) * n / fs)
            z = signal.sosfiltfilt(self._sos, shifted)
            narrow = signal.resample_poly(z, 1, self._decimation)
            freq = np.angle(narrow[1:] * narrow[:-1].conj()) * detection_fs / (2 * np.pi)
            smooth = ndimage.uniform_filter1d(freq, max(1, int(detection_fs / rate * .5)))
            # A known preamble+sync with balanced tones rejects CFO.
            numerator = signal.correlate(smooth, kernel, mode="valid", method="direct")
            total = signal.correlate(smooth * smooth, squares, mode="valid", method="direct")
            mean = signal.correlate(smooth, squares, mode="valid", method="direct") / count
            denom = np.sqrt(np.maximum(count * (total - count * mean * mean), 1e-12))
            scores = numerator / denom
            peaks, _ = signal.find_peaks(scores, height=.68,
                                         distance=int(self.phy.peak_distance_s * detection_fs))
            if not len(peaks):
                continue
            inst = np.angle(z[1:] * z[:-1].conj()) * fs / (2 * np.pi)
            inst = signal.sosfiltfilt(self._post_sos, inst)
            averaged = ndimage.uniform_filter1d(inst, max(1, int(period * .5)))
            amp = ndimage.uniform_filter1d(abs(z), max(1, int(fs * .0004)))
            baseline = float(np.median(amp)) + 1e-20
            for peak in peaks:
                center0 = peak * self._decimation
                preamble_start = center0 - period / 2
                if (preamble_start < period
                        or preamble_start + period * (self.phy.frame_bits + 2) > len(z) - period):
                    continue
                pre_amp = float(np.median(_interp(amp, preamble_start + (np.arange(header) + .5) * period)))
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
                               time_s=timestamp, symbol_rate=rate, band=self.band.name,
                               phy=self.phy.name,
                               rf_metrics={"preamble_score": best["preamble_score"],
                                           "detection_score": float(scores[peak]),
                                           "amplitude_over_baseline": pre_amp / baseline,
                                           "tone_separation_hz": best["separation"],
                                           "carrier_offset_hz": best["cfo"],
                                           "demodulators": sorted(r["method"] for r in valid)},
                               tail_bits=best["tail_bits"],
                               zero_tail_observed=best["tail_bits"] == "0" * self.phy.tail_bits)
                self.stats["checksum_valid"] += 1
                self.stats["position_candidates"] += decoded["latitude"] is not None
                result.append(decoded)
        return result

    def _demodulate(self, z, averaged, nominal, period):
        expected = self._expected
        header = self._header_bits
        frame = self.phy.frame_bits
        low_hz, high_hz = self.phy.separation_hz
        shifts = np.linspace(-.4, .4, 65) * period
        centers = nominal + shifts[:, None] + (np.arange(header) + .5) * period
        vals = _interp(averaged, centers)
        high = np.median(vals[:, expected > 0], axis=1)
        low = np.median(vals[:, expected < 0], axis=1)
        scales = np.maximum((high - low) / 2, 1)
        normalized = (vals - ((high + low) / 2)[:, None]) / scales[:, None]
        errors = np.sum((normalized > 0) != (expected > 0), axis=1)
        fit_scores = np.mean(np.minimum(normalized * expected, 1.2), axis=1)
        # Maximizing a separately normalized score at each phase can prefer a
        # transition (tiny tone separation) over symbol centers. The balanced
        # known preamble's raw correlation instead measures RF eye opening.
        eye_opening = np.mean(vals * expected, axis=1)
        best = int(np.argmax(np.where(errors == errors.min(), eye_opening, -np.inf)))
        separation = float(high[best] - low[best])
        if errors[best] or fit_scores[best] < .45 or not low_hz < separation < high_hz:
            return []
        offset = nominal + shifts[best]
        values = _interp(averaged, offset + (np.arange(frame) + .5) * period)
        midpoint = float((high[best] + low[best]) / 2)
        bits = values > midpoint
        output = []

        def candidate(bits, start, score, method):
            payload = np.packbits(bits[header:header + self._body_bits]).tobytes()
            if position_candidate(payload):
                output.append(dict(payload=payload, preamble_start=float(start), preamble_score=float(score),
                                   separation=separation, cfo=midpoint, method=method,
                                   tail_bits="".join("1" if b else "0"
                                                     for b in bits[header + self._body_bits:frame])))

        candidate(bits, offset, fit_scores[best], "averaged_frequency")
        # Independently fit a tone-energy slicer using only known preamble bits.
        c0 = _tone_integrals(z, self.sample_rate, float(low[best]))
        c1 = _tone_integrals(z, self.sample_rate, float(high[best]))
        e0 = _tone_energy(c0, centers, .65 * period)
        e1 = _tone_energy(c1, centers, .65 * period)
        soft = (e1 - e0) / np.maximum(e1 + e0, 1e-20)
        errors = np.sum((soft > 0) != (expected > 0), axis=1)
        scores = np.mean(soft * expected, axis=1)
        k = int(np.argmax(np.where(errors == errors.min(), scores, -np.inf)))
        if not errors[k] and scores[k] > .25:
            start = nominal + shifts[k]
            ats = start + (np.arange(frame) + .5) * period
            p0, p1 = _tone_energy(c0, ats, .65 * period), _tone_energy(c1, ats, .65 * period)
            candidate(p1 > p0, start, scores[k], "tone_energy")
        return output
