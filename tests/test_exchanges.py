import csv
import json
from pathlib import Path
import unittest

from atemos.handheld import inspect_request
from atemos.protocol import crc8
from examples.read_exchanges import READERS

ROOT = Path(__file__).resolve().parents[1]
CASES = json.loads((ROOT / "examples/exchange-bodies.json").read_text())


class ExchangeReference(unittest.TestCase):
    def test_examples(self):
        for case in CASES:
            with self.subTest(case=case["name"]):
                read = READERS[case["context"]]
                result = read(bytes.fromhex(case["body"]))
                for field, value in case["expected"].items():
                    self.assertEqual(result[field], value)
                if result.get("report_type") == 0:
                    self.assertEqual([r["light"] for r in result["rules"]], [1, 2, 3, 0, 0, 0])
                if result.get("report_type") in (1, 2, 3, 4, 6):
                    self.assertEqual((result["latitude_raw15"], result["longitude_raw17"]),
                                     (0x123, 0x23))

    def test_integrity_of_large_request(self):
        sample = next(c for c in CASES if c["name"] == "handheld requests large report")
        body = bytearray.fromhex(sample["body"])
        for bit in range(80):
            damaged = bytearray(body)
            damaged[bit // 8] ^= 1 << (bit % 8)
            with self.subTest(bit=bit), self.assertRaises(ValueError):
                inspect_request(damaged)

    def test_zero_id_needs_context(self):
        body = bytes(9)
        result = inspect_request(body + bytes([crc8(body, 0)]))
        self.assertIn("context_required", result["action"])

    def test_short_request_has_unchecked_integrity(self):
        for trailer in (0x00, 0xff):
            result = inspect_request(bytes([0x42, 3, 0xda, trailer]))
            self.assertEqual(result["integrity"], "unchecked_saved_context_required")

    def test_table_covers_each_byte_once(self):
        with (ROOT / "reference/large-report-bytes.csv").open() as source:
            rows = list(csv.DictReader(source))
        self.assertCountEqual([(int(r["type"]), int(r["byte_offset"])) for r in rows],
                              [(kind, offset) for kind in range(8) for offset in range(18)])
        for row in rows:
            self.assertEqual(int(row["emitted_by_7_10"]), int(row["type"] != "4"))

    def test_completion_paths(self):
        from examples.completion import ReplyState, complete
        state = ReplyState(7)
        path = [state.pending]
        for _ in range(5):
            state = complete(state, snapshot=state.pending, success=True)
            path.append(state.pending)
        self.assertEqual(path, [7, 6, 10, 11, 8, 31])
        self.assertEqual(complete(ReplyState(7), snapshot=7, success=False), ReplyState(7))
        self.assertEqual(complete(ReplyState(8), snapshot=7, success=True), ReplyState(8))
        self.assertEqual(complete(ReplyState(8, repeat_status=True), snapshot=8, success=True),
                         ReplyState(8))
        blocked = ReplyState(6, extended_enabled=False)
        self.assertEqual(complete(blocked, snapshot=0xff, success=True), blocked)
        reset = ReplyState(6, internal_request=0x12)
        self.assertEqual(complete(reset, snapshot=6, success=True), ReplyState(31))
