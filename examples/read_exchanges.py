"""Decode the invented handheld and collar bodies in exchange-bodies.json."""
import json
from pathlib import Path

from atemos.handheld import inspect_request
from atemos.protocol import decode_body
from atemos.pairing import inspect_advertisement


READERS = {"handheld": inspect_request, "telemetry": decode_body, "pairing": inspect_advertisement}


def main():
    cases = json.loads(Path(__file__).with_name("exchange-bodies.json").read_text())
    for case in cases:
        read = READERS[case["context"]]
        result = read(bytes.fromhex(case["body"]))
        print(json.dumps({"example": case["name"], **result}))


if __name__ == "__main__":
    main()
