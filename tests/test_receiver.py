import io
import unittest
from pathlib import Path

from atemos.__main__ import read_iq
from atemos.receiver import StreamingDecoder
from examples.make_iq import fixture

BODY = bytes.fromhex((Path(__file__).resolve().parents[1] / "examples/position.hex").read_text())


def receive(data):
    return list(read_iq(io.BytesIO(data), StreamingDecoder(250000)))


class SyntheticIQ(unittest.TestCase):
    def test_window_seam_and_eof(self):
        frames = receive(fixture(BODY))
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0]["payload_hex"], BODY.hex())
        self.assertEqual(frames[0]["channel_hz"], 169437500)
        self.assertIsNone(frames[0]["latitude"])

    def test_corrupt_and_noise(self):
        self.assertEqual(receive(fixture(BODY[:-1] + bytes([BODY[-1] ^ 1]))), [])
        self.assertEqual(receive(fixture(BODY, include_burst=False)), [])

    def test_incomplete_iq_pair(self):
        with self.assertRaisesRegex(ValueError, "halfway"):
            receive(b"\x00")
