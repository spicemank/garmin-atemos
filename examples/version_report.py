"""Model the collar's extended software-version reply. Output is a hex body."""
from atemos.protocol import crc8


def version_report():
    # Example address and firmware version 710. The constructor clears padding.
    fields = bytes([0x42, 5]) + (710).to_bytes(2, "little") + bytes(3)
    inner = fields + bytes([crc8(fields, 0xAF)])
    return inner + bytes([crc8(inner, 0xD5, reflected=True)])


if __name__ == "__main__":
    print(version_report().hex())
