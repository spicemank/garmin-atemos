"""Read public fields from an eight-byte Atemos pairing advertisement."""
from .protocol import RATES, crc8


def inspect_advertisement(body):
    if len(body) != 8:
        raise ValueError("A pairing advertisement body has eight bytes")
    if body[6] not in (0xF1, 0xF2):
        raise ValueError("Unrecognized pairing advertisement marker")
    if crc8(body[:7], 0xAF, reflected=True) != body[7]:
        raise ValueError("Invalid pairing advertisement CRC")
    rate = (body[1] >> 3) & 7
    model = (body[2] >> 5) | ((body[4] & 15) << 3)
    return dict(family="pairing_advertisement", marker=f"{body[6]:02x}",
                channel_index=body[1] & 7, slot=body[2] & 31, rate_enum=rate,
                interval_s=RATES[rate] if rate < len(RATES) else None,
                flag_raw=(body[3] >> 4) & 3, model_code=model,
                firmware_model_byte={0: 0x0E, 1: 0x0F, 2: 0xFE}.get(model),
                integrity="crc_matches")
