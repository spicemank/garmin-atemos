import unittest

from atemos.handheld import large_operation, ordinary_operation
from atemos.pairing import inspect_advertisement


class PairingTests(unittest.TestCase):
    def test_bad_marker_even_with_valid_crc(self):
        from atemos.protocol import crc8
        data = bytes.fromhex("005223100000aa")
        with self.assertRaisesRegex(ValueError, "marker"):
            inspect_advertisement(data + bytes([crc8(data, 0xaf, reflected=True)]))

    def test_length_and_corruption(self):
        body = bytes.fromhex("005223100000f23c")
        for size in (0, 4, 7, 9):
            with self.subTest(size=size), self.assertRaises(ValueError):
                inspect_advertisement(bytes(size))
        for bit in range(64):
            broken = bytearray(body)
            broken[bit // 8] ^= 1 << (bit % 8)
            with self.subTest(bit=bit), self.assertRaises(ValueError):
                inspect_advertisement(broken)

    def test_registration_rate_and_default_edges(self):
        self.assertTrue(ordinary_operation(0xc3)["within_address_space"])
        self.assertFalse(ordinary_operation(0xc4)["within_address_space"])
        self.assertEqual(ordinary_operation(0xdc)["requested_seconds"], 120)
        self.assertIsNone(ordinary_operation(0xdd)["requested_seconds"])
        self.assertEqual(ordinary_operation(0xe4), ordinary_operation(0xff))
        self.assertEqual(ordinary_operation(0xe1)["action"], "ordinary_no_op")

    def test_large_dispatch_boundaries(self):
        for op in (79, 87, 90, 93, 360, 362, 364, 366, 0xffffffff):
            with self.subTest(op=op):
                self.assertEqual(large_operation(op)["action"], "large_no_op")
        self.assertEqual(large_operation(98)["action"], "clear_peer_cache")
        self.assertEqual(large_operation(99)["requested_limit"], 0)
        self.assertEqual(large_operation(354)["requested_limit"], 255)
        self.assertEqual(large_operation(355)["requested_seconds"], 2.5)
