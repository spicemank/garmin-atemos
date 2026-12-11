import io
import unittest
from pathlib import Path

from atemos.__main__ import read_iq
from atemos.receiver import StreamingDecoder
from examples.make_iq import band_fixture, fixture

BODY = bytes.fromhex((Path(__file__).resolve().parents[1] / "examples/position.hex").read_text())


def receive(data, decoder=None):
    return list(read_iq(io.BytesIO(data), decoder or StreamingDecoder(250000)))


class SyntheticIQ(unittest.TestCase):
    def test_window_seam_and_eof(self):
        frames = receive(fixture(BODY))
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0]["payload_hex"], BODY.hex())
        self.assertEqual(frames[0]["channel_hz"], 169437500)
        self.assertEqual((frames[0]["band"], frames[0]["phy"]), ("eu-169", "ordinary"))
        self.assertIsNone(frames[0]["latitude"])

    def test_corrupt_and_noise(self):
        self.assertEqual(receive(fixture(BODY[:-1] + bytes([BODY[-1] ^ 1]))), [])
        self.assertEqual(receive(fixture(BODY, include_burst=False)), [])

    def test_incomplete_iq_pair(self):
        with self.assertRaisesRegex(ValueError, "halfway"):
            receive(b"\x00")


class MursBand(unittest.TestCase):
    def decode_channel(self, band, channel_index):
        data, tuning = band_fixture(BODY, band, channel_index=channel_index)
        decoder = StreamingDecoder(250000, tuning["center_hz"], band=band)
        frames = receive(data, decoder)
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0]["payload_hex"], BODY.hex())
        self.assertEqual(frames[0]["channel_hz"], tuning["channel_hz"])
        self.assertEqual(frames[0]["band"], band)
        return frames[0]

    def test_narrowband_murs_channels(self):
        for index in range(3):
            with self.subTest(channel_index=index):
                self.decode_channel("us-murs-low", index)

    def test_wideband_murs_channels(self):
        for index in range(2):
            with self.subTest(channel_index=index):
                self.decode_channel("us-murs-high", index)

    def test_full_murs_band_does_not_fit_one_capture(self):
        with self.assertRaisesRegex(ValueError, "No us-murs channel lies inside"):
            StreamingDecoder(250000, band="us-murs")

    def test_partial_coverage_reports_skipped_channels(self):
        decoder = StreamingDecoder(250000, 151867500, band="us-murs")
        self.assertEqual(decoder.channels, (151820000, 151880000, 151940000))
        self.assertEqual(decoder.skipped_channels, (154570000, 154600000))
        self.assertEqual(decoder.stats["channels_skipped"], 2)

    def test_explicit_channel_must_be_reachable(self):
        with self.assertRaisesRegex(ValueError, "outside the sampled RF passband"):
            StreamingDecoder(250000, 151867500, [154570000], band="us-murs")


class Profiles(unittest.TestCase):
    def test_alternate_phy_round_trip(self):
        data, tuning = band_fixture(BODY, "eu-169", channel_index=1)
        decoder = StreamingDecoder(250000, tuning["center_hz"], band="eu-169", phy="ordinary")
        self.assertEqual(len(receive(data, decoder)), 1)
        # The 4,000 symbol/s profile has a different preamble length and sync
        # byte, so an ordinary burst must not decode under it.
        other = StreamingDecoder(250000, tuning["center_hz"], band="eu-169", phy="alternate")
        self.assertEqual(receive(data, other), [])

    def test_unknown_profile(self):
        with self.assertRaisesRegex(ValueError, "Unknown PHY"):
            StreamingDecoder(250000, phy="fsk9600")
