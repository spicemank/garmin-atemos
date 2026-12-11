"""Decode ordinary, extended and large Atemos telemetry using the 7.10 layouts.

Nothing here depends on a radio frequency. Channel plans live in
:mod:`atemos.bands`; ``CHANNELS`` is re-exported for callers that predate it.
"""
import math

from .bands import CHANNELS  # noqa: F401  (backwards-compatible re-export)

QUANTUM = 360 / 2**24
RATES = (2.5, 5, 10, 30, 120)
BATTERY = ("0–10%", "11–25%", "26–50%", "51–75%", "76–100%")
BEHAVIORS = ("parked", "moving_or_unavailable", "on_point", "treed")


def position_checksum(body):
    if len(body) != 9:
        raise ValueError("Expected a nine-byte position body")
    state = 0x5FA
    for octet in body[:7] + bytes([body[7] >> 2]):
        state ^= octet
        for _ in range(8):
            state = (state >> 1) ^ (0x712 if state & 1 else 0)
    return state & 0x3FF


def crc8(data, seed, *, reflected=False):
    for octet in data:
        seed ^= octet
        for _ in range(8):
            if reflected:
                seed = (seed >> 1) ^ (0x8C if seed & 1 else 0)
            else:
                seed = ((seed << 1) & 255) ^ (0x97 if seed & 128 else 0)
    return seed


def extended_check(body):
    return (len(body) == 9 and crc8(body[:7], 0xAF) == body[7]
            and crc8(body[:8], 0xD5, reflected=True) == body[8])


def position_check(body):
    return (len(body) == 9 and (body[7] & 0x1C) == 0
            and position_checksum(body) == ((body[7] & 3) << 8 | body[8]))


def position_candidate(body):
    return position_check(body) and not extended_check(body)


def aliases(residue, width, low, high):
    base = residue * QUANTUM
    step = (1 << width) * QUANTUM
    for k in range(math.ceil((low - base) / step), math.floor((high - base) / step) + 1):
        yield base + k * step


def distance_km(lat, lon, reference):
    a, b = math.radians(lat), math.radians(reference[0])
    h = (math.sin((a - b) / 2)**2
         + math.cos(a) * math.cos(b) * math.sin(math.radians(lon - reference[1]) / 2)**2)
    return 12742.0176 * math.asin(math.sqrt(max(0, min(1, h))))


def validate_region(reference, radius_km):
    if radius_km is not None and (not math.isfinite(radius_km) or radius_km <= 0):
        raise ValueError("Radius must be positive and finite")
    if reference is not None:
        lat, lon = reference
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError("Reference must be a latitude and longitude in degrees")


def decode_position(body, reference=None, radius_km=None):
    validate_region(reference, radius_km)
    if not position_candidate(body):
        raise ValueError("Body failed ordinary position checks or matched both families")
    lat_raw = (body[1] << 9) | (body[2] << 1) | (body[3] >> 7)
    lon_raw = ((body[3] & 127) << 12) | (body[4] << 4) | (body[5] >> 4)
    battery, rate = divmod(body[6] >> 3, 6)
    result = dict(family="position", payload_hex=body.hex(), latitude_raw17=lat_raw,
                  longitude_raw19=lon_raw, latitude=None, longitude=None,
                  position_status="reference_needed", gnss_quality=(body[5] >> 2) & 3,
                  behavior=BEHAVIORS[body[5] & 3], rate_enum=rate, battery_bucket=battery,
                  interval_s=RATES[rate] if rate < len(RATES) else None,
                  battery_range=BATTERY[battery] if battery < len(BATTERY) else None)
    if reference is None:
        return result
    candidates = {}
    for lat in aliases(lat_raw, 17, -90, 90):
        for lon in aliases(lon_raw, 19, -180, 180):
            # The antimeridian and poles have duplicate coordinate representations.
            longitude = 0.0 if abs(lat) == 90 else (-180.0 if lon == 180 else lon)
            distance = distance_km(lat, longitude, reference)
            if radius_km is None or distance <= radius_km:
                candidates[lat, longitude] = distance
    result["candidate_count"] = len(candidates)
    if radius_km is None:
        result["latitude"], result["longitude"] = min(candidates, key=candidates.get)
        result["position_status"] = "nearest_to_reference"
    elif len(candidates) == 1:
        result["latitude"], result["longitude"] = next(iter(candidates))
        result["position_status"] = "unique_in_region"
    else:
        result["position_status"] = "ambiguous_region" if candidates else "outside_region"
    return result


def decode_large_report(body):
    """Read an 18-byte collar report using the large-window field layout."""
    if len(body) != 18 or crc8(body[:-1], 0) != body[-1]:
        raise ValueError("Invalid large-report length or CRC")
    kind = body[4]
    result = dict(family="large_report", report_type=kind, payload_hex=body.hex(),
                  device_id=int.from_bytes(body[:4], "little"),
                  layout_7_10=("parser_only" if kind == 4 else
                               "emitted" if kind < 8 else "unknown"))
    if kind in (1, 2, 3, 4, 6):
        packed = int.from_bytes(body[5:9], "little")
        result.update(latitude_raw15=packed & 0x7fff, longitude_raw17=packed >> 15)
    if kind == 0:
        packed = int.from_bytes(body[7:11], "little")
        rules = []
        for index in range(6):
            pair = (packed >> (5 * index)) & 31
            rules.append(dict(light=pair & 3, secondary_raw=pair >> 2))
        result.update(config_selector=body[5], nested_selector=body[6],
                      rules=rules, bark_threshold=body[11])
    elif kind == 1:
        result.update(behavior_raw=body[13] & 7, gnss_quality=(body[13] >> 3) & 3,
                      rate_enum=body[13] >> 5, bark_rate_raw=body[14],
                      level_raw=body[15] & 127, flag_raw=body[15] >> 7)
    elif kind == 2:
        result.update(light_pattern=body[13] & 3, rescue_state=(body[13] >> 2) & 3,
                      automatic_light_state=(body[13] >> 4) & 3)
    elif kind == 3:
        result["recognized_bark_count"] = int.from_bytes(body[15:17], "little")
    elif kind == 4:
        result.update(status_low2=body[13] & 3, status_middle5=(body[13] >> 2) & 31,
                      status_high1=body[13] >> 7, rate_enum=body[14] & 7)
    elif kind == 5:
        result["auxiliary_byte"] = body[9]
        result["capabilities"] = int.from_bytes(body[5:9], "little")
    elif kind == 6:
        result.update(signed_byte=int.from_bytes(body[13:14], "little", signed=True),
                      signed_word=int.from_bytes(body[14:16], "little", signed=True))
    elif kind == 7:
        result.update(software_version_code=int.from_bytes(body[5:7], "little"),
                      product_char_code=body[7], product_number=int.from_bytes(body[8:10], "little"),
                      suffix=body[10])
    return result


def decode_body(body, reference=None, radius_km=None):
    validate_region(reference, radius_km)
    if len(body) == 18:
        return decode_large_report(body)
    if len(body) != 9:
        raise ValueError("Expected a 9-byte or 18-byte telemetry body")
    if not extended_check(body):
        return decode_position(body, reference, radius_km)
    if position_check(body):
        raise ValueError("Ambiguous nine-byte family")
    subtype = body[1]
    result = dict(family="extended", subtype=subtype, payload_hex=body.hex(),
                  known_subtype=subtype in (0, 1, 2, 3, 5, 6))
    if subtype in (1, 2):
        field = "capabilities" if subtype == 1 else "device_id"
        result[field] = int.from_bytes(body[2:6], "little")
    elif subtype == 3:
        result.update(rescue_state=(body[2] >> 2) & 3, light_pattern=body[2] & 3)
    elif subtype == 5:
        result["software_version_code"] = int.from_bytes(body[2:4], "little")
    elif subtype == 6:
        result.update(product_char_code=body[2], product_number=int.from_bytes(body[3:5], "little"),
                      suffix=body[5])
    return result
