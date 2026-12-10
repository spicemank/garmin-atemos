"""Read an Atemos telemetry body or a raw unsigned 8-bit interleaved I/Q stream."""
import argparse
from contextlib import nullcontext
import json
import sys

from .protocol import decode_body, validate_region


def read_iq(stream, decoder):
    import numpy as np
    carry = b""
    while block := stream.read(65536):
        block = carry + block
        end = len(block) - len(block) % 2
        carry = block[end:]
        samples = (np.frombuffer(block[:end], dtype=np.uint8).astype(np.float32) - 127.5) / 127.5
        yield from decoder.feed(samples.view(np.complex64))
    if carry:
        raise ValueError("Truncated input ends halfway through an I/Q pair")
    yield from decoder.flush()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="action", required=True)
    decode = commands.add_parser("decode", help="read a 9-byte or 18-byte telemetry body")
    decode.add_argument("hex", help="body only, without preamble or sync")
    pairing = commands.add_parser("pairing", help="inspect an eight-byte pairing advertisement")
    pairing.add_argument("hex", help="advertisement body in hex")
    handheld = commands.add_parser("handheld", help="inspect a known handheld request body")
    handheld.add_argument("hex", help="4-byte ordinary or 10-byte large request")
    listen = commands.add_parser("listen", help="receive ordinary position bursts from CU8")
    listen.add_argument("file", help="raw CU8 file, or - for stdin")
    listen.add_argument("--sample-rate", type=int, default=250000, help="complex samples/s")
    listen.add_argument("--center-hz", type=int, default=169400000)
    listen.add_argument("--channel-hz", type=int, action="append", help="channel to search (repeatable)")
    for sub in (decode, listen):
        sub.add_argument("--reference", type=float, nargs=2, metavar=("LAT", "LON"),
                         help="select the position nearest this latitude and longitude")
        sub.add_argument("--radius-km", type=float,
                         help="require exactly one position within this distance of the reference")
    args = parser.parse_args()
    try:
        if args.action == "pairing":
            from .pairing import inspect_advertisement
            print(json.dumps(inspect_advertisement(bytes.fromhex(args.hex)), indent=2))
            return
        if args.action == "handheld":
            from .handheld import inspect_request
            print(json.dumps(inspect_request(bytes.fromhex(args.hex)), indent=2))
            return
        validate_region(args.reference, args.radius_km)
        if args.action == "decode":
            result = decode_body(bytes.fromhex(args.hex), args.reference, args.radius_km)
            print(json.dumps(result, indent=2, ensure_ascii=False))
            return
        try:
            from .receiver import StreamingDecoder
        except ModuleNotFoundError as exc:
            parser.error(f"Missing receiver dependency {exc.name}. Install requirements-rx.txt")
        decoder = StreamingDecoder(args.sample_rate, args.center_hz, args.channel_hz,
                                   args.reference, args.radius_km)
        source = nullcontext(sys.stdin.buffer) if args.file == "-" else open(args.file, "rb")
        with source as stream:
            for frame in read_iq(stream, decoder):
                print(json.dumps(frame, ensure_ascii=False), flush=True)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
