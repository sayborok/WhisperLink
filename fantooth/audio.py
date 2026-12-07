import math
import threading
from collections.abc import Callable
from pathlib import Path

import numpy as np
import sounddevice as sd

from .config import ModemConfig
from .modem import demodulate_frame, modulate_bytes
from .protocol import (
    MAX_BODY_SIZE,
    Frame,
    encode_frame,
    prepare_payload,
    restore_payload,
)


def _play_frames(frames: list[Frame], config: ModemConfig, gap_seconds: float = 0.15) -> None:
    pad = np.zeros(int(config.sample_rate * 0.1), dtype=np.float32)
    gap = np.zeros(int(config.sample_rate * gap_seconds), dtype=np.float32)

    for idx, frame in enumerate(frames):
        wave = modulate_bytes(encode_frame(frame, config), config)
        chunk = np.concatenate([pad, wave, pad if idx == len(frames) - 1 else gap])
        sd.play(chunk, samplerate=config.sample_rate, blocking=True)


def build_frames(
    data: bytes,
    *,
    compress: bool = True,
    passphrase: str | None = None,
    is_file: bool = False,
    chunk_size: int = 160,
) -> list[Frame]:
    if chunk_size > MAX_BODY_SIZE:
        raise ValueError(f"chunk_size must be <= {MAX_BODY_SIZE}")

    body, flags = prepare_payload(
        data,
        compress=compress,
        passphrase=passphrase,
        is_file=is_file,
    )
    total = max(1, math.ceil(len(body) / chunk_size))
    if total > 255:
        raise ValueError("Payload too large (exceeds 255 chunks)")

    return [
        Frame(
            payload=body[i * chunk_size : (i + 1) * chunk_size],
            seq=i,
            total=total,
            flags=flags,
        )
        for i in range(total)
    ]


def send_bytes(
    payload: bytes,
    config: ModemConfig | None = None,
    *,
    compress: bool = True,
    passphrase: str | None = None,
) -> int:
    cfg = config or ModemConfig()
    frames = build_frames(payload, compress=compress, passphrase=passphrase)
    _play_frames(frames, cfg)
    return len(frames)


def send_file(
    path: Path,
    config: ModemConfig | None = None,
    *,
    compress: bool = True,
    passphrase: str | None = None,
) -> int:
    cfg = config or ModemConfig()
    name_bytes = path.name.encode("utf-8")
    if len(name_bytes) > 255:
        raise ValueError("Filename too long")
    blob = bytes([len(name_bytes)]) + name_bytes + path.read_bytes()
    frames = build_frames(blob, compress=compress, passphrase=passphrase, is_file=True)
    _play_frames(frames, cfg)
    return len(frames)


def unpack_file_blob(blob: bytes) -> tuple[str, bytes]:
    if not blob:
        raise ValueError("Empty file blob")
    name_len = blob[0]
    name = Path(blob[1 : 1 + name_len].decode("utf-8", errors="replace")).name
    return name or "received.bin", blob[1 + name_len :]


def listen_continuous(
    on_message: Callable[[bytes, bool], None],
    config: ModemConfig | None = None,
    *,
    passphrase: str | None = None,
    window_seconds: float = 8.0,
    check_interval: float = 0.4,
    on_chunk: Callable[[int, int], None] | None = None,
    stop_event: threading.Event | None = None,
) -> None:
    cfg = config or ModemConfig()
    max_samples = int(cfg.sample_rate * window_seconds)
    step_samples = int(cfg.sample_rate * check_interval)
    buf = np.zeros(0, dtype=np.float32)
    since_check = 0
    chunks: dict[int, bytes] = {}
    expected_total = 0
    current_flags = 0

    def callback(indata: np.ndarray, frames: int, _time, _status) -> None:
        nonlocal buf, since_check
        mono = indata[:, 0].copy()
        buf = np.concatenate([buf, mono])
        if len(buf) > max_samples:
            buf = buf[-max_samples:]
        since_check += frames

    with sd.InputStream(
        samplerate=cfg.sample_rate,
        channels=1,
        dtype="float32",
        callback=callback,
    ):
        while stop_event is None or not stop_event.is_set():
            sd.sleep(int(check_interval * 1000))
            if stop_event is not None and stop_event.is_set():
                break
            if since_check < step_samples or len(buf) < cfg.chirp_samples + cfg.samples_per_symbol * 16:
                continue
            since_check = 0
            frame = demodulate_frame(buf.copy(), cfg)
            if frame is None:
                continue

            buf = np.zeros(0, dtype=np.float32)

            if frame.total == 1:
                try:
                    data = restore_payload(frame.payload, frame.flags, passphrase=passphrase)
                except Exception:
                    continue
                on_message(data, frame.is_file)
                continue

            if frame.total != expected_total or frame.flags != current_flags:
                chunks.clear()
                expected_total = frame.total
                current_flags = frame.flags

            chunks[frame.seq] = frame.payload
            if on_chunk:
                on_chunk(len(chunks), expected_total)

            if len(chunks) == expected_total:
                joined = b"".join(chunks[i] for i in range(expected_total))
                flags = current_flags
                chunks.clear()
                expected_total = 0
                try:
                    data = restore_payload(joined, flags, passphrase=passphrase)
                except Exception:
                    continue
                on_message(data, bool(flags & 0x04))


def calibrate(
    frequencies: tuple[float, ...] = (
        17500.0,
        18000.0,
        18300.0,
        18600.0,
        18900.0,
        19200.0,
        19500.0,
        19800.0,
        20100.0,
        20500.0,
    ),
    tone_duration: float = 0.25,
    config: ModemConfig | None = None,
) -> list[tuple[float, float]]:
    cfg = config or ModemConfig()
    n = int(cfg.sample_rate * tone_duration)
    t = np.arange(n, dtype=np.float64) / cfg.sample_rate
    fade_len = min(int(cfg.sample_rate * 0.015), n // 4)
    fade = 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, fade_len)))

    results: list[tuple[float, float]] = []
    for freq in frequencies:
        tone = (np.sin(2.0 * np.pi * freq * t) * cfg.amplitude).astype(np.float32)
        tone[:fade_len] *= fade
        tone[-fade_len:] *= fade[::-1]

        rec = sd.playrec(tone, samplerate=cfg.sample_rate, channels=1, dtype="float32", blocking=True)
        mono = rec[:, 0].astype(np.float64)
        trim = n // 5
        seg = mono[trim:-trim]
        seg_t = np.arange(len(seg), dtype=np.float64) / cfg.sample_rate
        mag = np.abs(np.dot(seg * np.hanning(len(seg)), np.exp(-2j * np.pi * freq * seg_t))) / len(seg)
        db = 20.0 * np.log10(max(float(mag), 1e-9))
        results.append((freq, float(db)))

    return results
