import argparse
import sys
from pathlib import Path

from .audio import calibrate, listen_continuous, send_bytes, send_file, unpack_file_blob
from .config import ModemConfig
from .modem import demodulate, encode_payload


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="fantooth",
        description="Near-ultrasonic acoustic data transfer over speaker and microphone.",
    )
    parser.add_argument("--tones", type=int, choices=(2, 4, 8), default=8, help="M-FSK tone count")
    parser.add_argument("--base-freq", type=float, default=18000.0, help="Lowest tone frequency in Hz")
    parser.add_argument("--freq-step", type=float, default=300.0, help="Spacing between tones in Hz")
    parser.add_argument("--symbol-ms", type=float, default=35.0, help="Symbol duration in ms")
    parser.add_argument("--volume", type=float, default=0.5, help="Output amplitude (0.0 - 1.0)")
    parser.add_argument("--key", default=None, help="Optional passphrase for AES-GCM encryption")
    parser.add_argument("--no-compress", action="store_true", help="Disable zlib compression")

    sub = parser.add_subparsers(dest="command", required=True)

    p_send = sub.add_parser("send", help="Transmit a UTF-8 message")
    p_send.add_argument("message", help="Text payload to transmit")

    p_file = sub.add_parser("send-file", help="Transmit a file in chunks")
    p_file.add_argument("path", type=Path, help="Path to file")

    p_listen = sub.add_parser("listen", help="Listen continuously and print or save received data")
    p_listen.add_argument("--out-dir", type=Path, default=Path("."), help="Directory for received files")

    sub.add_parser("calibrate", help="Measure speaker-to-mic response across ultrasonic band")

    p_loop = sub.add_parser("loopback", help="In-memory encode/decode self-test")
    p_loop.add_argument("message", help="Text payload to test")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = _build_parser().parse_args(argv)
    cfg = ModemConfig(
        tones=args.tones,
        base_freq=args.base_freq,
        freq_step=args.freq_step,
        symbol_duration=args.symbol_ms / 1000.0,
        amplitude=max(0.0, min(1.0, args.volume)),
    )
    compress = not args.no_compress

    if args.command == "send":
        data = args.message.encode("utf-8")
        print(f"Sending {len(data)} bytes ({cfg.tones}-FSK, {cfg.frequencies[0]:.0f}-{cfg.frequencies[-1]:.0f} Hz)...")
        n_frames = send_bytes(data, cfg, compress=compress, passphrase=args.key)
        print(f"Done ({n_frames} frame(s)).")
        return 0

    if args.command == "send-file":
        if not args.path.is_file():
            print(f"File not found: {args.path}", file=sys.stderr)
            return 1
        print(f"Sending file {args.path.name} ({args.path.stat().st_size} bytes)...")
        n_frames = send_file(args.path, cfg, compress=compress, passphrase=args.key)
        print(f"Done ({n_frames} chunk(s)).")
        return 0

    if args.command == "listen":
        out_dir: Path = args.out_dir
        out_dir.mkdir(parents=True, exist_ok=True)
        print(f"Listening ({cfg.tones}-FSK, {cfg.frequencies[0]:.0f}-{cfg.frequencies[-1]:.0f} Hz, Ctrl+C to stop)...")

        def handle(data: bytes, is_file: bool) -> None:
            if is_file:
                name, content = unpack_file_blob(data)
                dest = out_dir / name
                dest.write_bytes(content)
                print(f"RX FILE: {dest} ({len(content)} bytes)")
            else:
                print(f"RX: {data.decode('utf-8', errors='replace')}")

        try:
            listen_continuous(
                handle,
                config=cfg,
                passphrase=args.key,
                on_chunk=lambda got, total: print(f"  chunk {got}/{total}"),
            )
        except KeyboardInterrupt:
            print("\nStopped.")
        return 0

    if args.command == "calibrate":
        print("Running ultrasonic frequency sweep...")
        for freq, db in calibrate(config=cfg):
            bar = "#" * max(0, int((db + 90) / 3))
            print(f"  {freq:7.0f} Hz | {db:6.1f} dB | {bar}")
        return 0

    if args.command == "loopback":
        raw = args.message.encode("utf-8")
        wave = encode_payload(raw, cfg, compress=compress, passphrase=args.key)
        decoded = demodulate(wave, cfg, passphrase=args.key)
        if decoded == raw:
            print(f"OK: {decoded.decode('utf-8')}")
            return 0
        print("FAIL: could not decode loopback signal", file=sys.stderr)
        return 1

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
