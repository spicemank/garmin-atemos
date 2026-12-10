"""Interpret an already separated body from an ordinary handheld command window."""
from .protocol import RATES, crc8


def ordinary_operation(op):
    if op < 0x40:
        return dict(action="training_request")
    if op < 0x60:
        return dict(action="light_tone_or_vibration_request")
    if op < 0xD0:
        return dict(action="registration_change", within_address_space=op < 0xC4)
    if op < 0xD8:
        return dict(action="dog_type", dog_type_raw=op - 0xD0)
    if op < 0xE0:
        rate = op - 0xD8
        return dict(action="update_interval", requested_enum=rate,
                    requested_seconds=RATES[rate] if rate < len(RATES) else None)
    if op in (0xE0, 0xE1, 0xE3):
        return dict(action="ordinary_no_op")
    if op in (0xE7, 0xE9):
        return dict(action="accessory_association_start_or_refresh")
    if 0xEA <= op <= 0xEC:
        return dict(action="accessory_camera_request")
    actions = {0xE2: "position_request", 0xE5: "enable_rescue", 0xE6: "disable_rescue",
               0xE8: "accessory_association_stop", 0xF7: "identification_request"}
    return dict(action=actions.get(op, "empty_extended_request"))


def large_operation(op):
    if op == 0:
        return dict(action="large_report_request")
    if 1 <= op <= 74 or op in (363, 365):
        return dict(action="hardware_output_request")
    if 75 <= op <= 78:
        return dict(action="light_pattern", pattern=op - 75)
    if op in (88, 89):
        return dict(action="enable_rescue" if op == 88 else "disable_rescue")
    if 94 <= op <= 97:
        return dict(action="dog_type", dog_type_raw=op - 94)
    if op == 98:
        return dict(action="clear_peer_cache")
    if 99 <= op <= 354:
        return dict(action="limit_cached_value", requested_limit=op - 99)
    if 355 <= op <= 359:
        return dict(action="update_interval", requested_seconds=RATES[op - 355])
    return dict(action="large_no_op")


def inspect_request(body):
    if len(body) == 4:
        return dict(family="ordinary_handheld", slot=body[1], operation=body[2],
                    integrity="unchecked_saved_context_required", **ordinary_operation(body[2]))
    if len(body) != 10:
        raise ValueError("Expected 4 or 10 bytes from a handheld command window")
    if crc8(body[:-1], 0) != body[-1]:
        raise ValueError("Invalid large handheld CRC")
    op = int.from_bytes(body[5:9], "little")
    ident = int.from_bytes(body[:4], "little")
    result = dict(family="large_handheld", device_id=ident, message_type=body[4],
                  value=op, integrity="crc_matches", action="uninterpreted")
    if body[4] == 0:
        if ident == 0:
            result["action"] = "acquisition_or_addressed_context_required"
        else:
            result.update(large_operation(op))
    return result
