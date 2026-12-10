import unittest
from pathlib import Path

from atemos.protocol import decode_body, position_checksum

EXAMPLES = Path(__file__).resolve().parents[1] / "examples"
POSITION = bytes.fromhex((EXAMPLES / "position.hex").read_text())
VERSION = bytes.fromhex((EXAMPLES / "version.hex").read_text())


class Samples(unittest.TestCase):
    def test_summary_and_crc(self):
        result = decode_body(POSITION)
        self.assertEqual(position_checksum(POSITION), 0x1ef)
        self.assertEqual((result["latitude_raw17"], result["longitude_raw19"]), (0x12345, 0x45678))
        self.assertEqual((result["behavior"], result["interval_s"]), ("moving_or_unavailable", 10))
        self.assertIsNone(result["latitude"])

    def test_nearest_without_radius(self):
        reference = (-3.4, -16.4)
        result = decode_body(POSITION, reference)
        self.assertEqual(result["position_status"], "nearest_to_reference")
        self.assertAlmostEqual(result["latitude"], -4.0250086784)
        self.assertAlmostEqual(result["longitude"], -16.4000129700)
        self.assertEqual(decode_body(POSITION, reference, 30)["position_status"], "outside_region")

    def test_nearest_across_antimeridian(self):
        result = decode_body(POSITION, (-4, -179.9))
        self.assertAlmostEqual(result["longitude"], 174.8499870300)

    def test_region(self):
        result = decode_body(POSITION, (-4, -16.4), 10)
        self.assertAlmostEqual(result["latitude"], -4.0250086784)
        self.assertAlmostEqual(result["longitude"], -16.4000129700)
        self.assertEqual(decode_body(POSITION, (0, 0), 1)["position_status"], "outside_region")
        self.assertEqual(decode_body(POSITION, (-4, -16.4), 400)["position_status"], "ambiguous_region")

    def test_corruption_and_wrong_length(self):
        for body in (POSITION, VERSION):
            for bit in range(72):
                damaged = bytearray(body)
                damaged[bit // 8] ^= 1 << (bit % 8)
                with self.subTest(body=body, bit=bit), self.assertRaises(ValueError):
                    decode_body(damaged)
        with self.assertRaises(ValueError):
            decode_body(POSITION[:-1])

    def test_reserved_bits(self):
        body = bytearray(POSITION)
        body[7] |= 4
        check = position_checksum(body)
        body[7] = body[7] & 252 | check >> 8
        body[8] = check & 255
        with self.assertRaises(ValueError):
            decode_body(body)

    def test_extended_version(self):
        result = decode_body(VERSION)
        self.assertEqual((result["family"], result["software_version_code"]), ("extended", 710))

    def test_version_constructor(self):
        from examples.version_report import version_report
        self.assertEqual(version_report(), VERSION)

    def test_large_product(self):
        body = bytes.fromhex((EXAMPLES / "product.hex").read_text())
        result = decode_body(body)
        self.assertEqual((result["software_version_code"], result["product_number"]), (710, 2895))
        with self.assertRaises(ValueError):
            decode_body(body[:-1] + bytes([body[-1] ^ 1]))
