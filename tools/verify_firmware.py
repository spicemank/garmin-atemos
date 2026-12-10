"""Verify firmware tables and synthetic envelopes against a local 7.10 image."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

IMAGE_SHA256 = "43d4e7c98c001d8ed8ad85cf2139688998d69a02ec473fa070101e208ccd1463"
TABLE_OFFSET = 0x3275A + (0xB009DA04 - 0xB0028000)


def table_entry(octet):
    for _ in range(8):
        octet = (octet >> 1) ^ (0x712 if octet & 1 else 0)
    return octet


def octet_entry(value, reflected):
    for _ in range(8):
        if reflected:
            value = (value >> 1) ^ (0x8c if value & 1 else 0)
        else:
            value = ((value << 1) & 255) ^ (0x97 if value & 128 else 0)
    return value


def lookup(data, table, state):
    for value in data:
        state = table[state ^ value]
    return state


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    args = parser.parse_args()
    image = args.image.read_bytes()
    if hashlib.sha256(image).hexdigest() != IMAGE_SHA256:
        parser.error("Image SHA-256 differs from the K5/KT15 7.10 research image")
    table = struct.unpack_from("<256H", image, TABLE_OFFSET)
    if table != tuple(map(table_entry, range(256))):
        parser.error("CRC table differs")
    body = bytes.fromhex((Path(__file__).resolve().parents[1] / "examples/position.hex").read_text())
    state = 0x5FA
    for octet in body[:7] + bytes([body[7] >> 2]):
        state = (state >> 8) ^ table[(state ^ octet) & 255]
    if (state & 1023) != ((body[7] & 3) << 8 | body[8]):
        parser.error("Example checksum differs from firmware table result")
    extended = image[0xa8016:0xa8116]
    reflected = image[0xa835e:0xa845e]
    large = image[0xa849c:0xa859c]
    for stored, reverse in ((extended, False), (reflected, True), (large, False)):
        if bytes(octet_entry(i, reverse) for i in range(256)) != stored:
            parser.error("CRC-8 table differs")
    continuation = 0x3275a + (0xb0096684 - 0xb0028000)
    if image[continuation:continuation + 7] != bytes.fromhex("04 08 06 10 04 0a 0c"):
        parser.error("Local TX completion switch differs")
    fixtures = Path(__file__).resolve().parents[1] / "examples/exchange-bodies.json"
    for case in json.loads(fixtures.read_text()):
        data = bytes.fromhex(case["body"])
        if len(data) == 9:
            valid = (lookup(data[:7], extended, 0xaf) == data[7]
                     and lookup(data[:8], reflected, 0xd5) == data[8])
        elif len(data) in (10, 18):
            valid = lookup(data[:-1], large, 0) == data[-1]
        elif len(data) == 8 and case["context"] == "pairing":
            valid = lookup(data[:7], reflected, 0xaf) == data[7]
        elif len(data) == 4:
            # Arbitrary test initializer for the invented short request vectors.
            valid = lookup(data[:3], reflected, 0x37) == data[3]
        else:
            valid = False
        if not valid:
            parser.error(f"Firmware-table mismatch in {case['name']}")
    print(f"Four CRC tables, completion switch and exchange fixtures match. Position checksum = 0x{state & 1023:03x}")


if __name__ == "__main__":
    main()
