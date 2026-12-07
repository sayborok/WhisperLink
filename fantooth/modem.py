import math
from collections.abc import Sequence

import numpy as np
from scipy.signal import butter, correlate, find_peaks, hilbert, sosfiltfilt

from .config import ModemConfig
from .protocol import (
    Frame,
    decode_body,
    decode_header,
    encode_frame,
    encoded_header_size,
    prepare_payload,
    restore_payload,
)


def bandpass_filter(signal: np.ndarray, config: ModemConfig) -> np.ndarray:
    nyquist = config.sample_rate / 2.0
    low = config.bandpass_low / nyquist
    high = min(config.bandpass_high / nyquist, 0.99)
    sos = butter(4, [low, high], btype="bandpass", output="sos")
    return sosfiltfilt(sos, signal)


def make_chirp(config: ModemConfig) -> np.ndarray:
    n = config.chirp_samples
    t = np.arange(n, dtype=np.float64) / config.sample_rate
    k = (config.chirp_end_freq - config.chirp_start_freq) / config.chirp_duration
    phase = 2.0 * np.pi * (config.chirp_start_freq * t + 0.5 * k * t * t)
    window = np.hanning(n)
    return (np.sin(phase) * window * config.amplitude).astype(np.float32)


def bytes_to_symbols(data: bytes, bits_per_symbol: int) -> list[int]:
    bits: list[int] = []
    for byte in data:
        for shift in range(7, -1, -1):
            bits.append((byte >> shift) & 1)

    rem = len(bits) % bits_per_symbol
    if rem:
        bits.extend([0] * (bits_per_symbol - rem))

    symbols: list[int] = []
    for i in range(0, len(bits), bits_per_symbol):
        val = 0
        for b in bits[i : i + bits_per_symbol]:
            val = (val << 1) | b
        symbols.append(val)
    return symbols


def symbols_to_bytes(symbols: Sequence[int], bits_per_symbol: int, byte_count: int) -> bytes:
    bits: list[int] = []
    for sym in symbols:
        for shift in range(bits_per_symbol - 1, -1, -1):
            bits.append((sym >> shift) & 1)

    needed = byte_count * 8
    bits = bits[:needed]
    out = bytearray()
    for i in range(0, len(bits), 8):
        val = 0
        for b in bits[i : i + 8]:
            val = (val << 1) | b
        out.append(val)
    return bytes(out)


def symbols_for_bytes(byte_count: int, bits_per_symbol: int) -> int:
    return math.ceil((byte_count * 8) / bits_per_symbol)


def modulate_bytes(data: bytes, config: ModemConfig | None = None) -> np.ndarray:
    cfg = config or ModemConfig()
    symbols = bytes_to_symbols(data, cfg.bits_per_symbol)
    if not symbols:
        return np.zeros(0, dtype=np.float32)

    sps = cfg.samples_per_symbol
    tone_freqs = np.array(cfg.frequencies, dtype=np.float64)
    freqs = np.repeat(tone_freqs[symbols], sps)

    ramp_len = max(1, int(cfg.sample_rate * 0.002))
    if ramp_len > 1 and len(freqs) > ramp_len:
        kernel = np.hanning(ramp_len)
        kernel /= kernel.sum()
        freqs = np.convolve(freqs, kernel, mode="same")

    phase = np.cumsum(2.0 * np.pi * freqs / cfg.sample_rate)
    wave = np.sin(phase) * cfg.amplitude

    fade_len = min(int(cfg.sample_rate * 0.008), len(wave) // 4)
    if fade_len > 1:
        fade = 0.5 * (1.0 - np.cos(np.linspace(0.0, np.pi, fade_len)))
        wave[:fade_len] *= fade
        wave[-fade_len:] *= fade[::-1]

    chirp = make_chirp(cfg)
    guard = np.zeros(cfg.guard_samples, dtype=np.float32)
    return np.concatenate([chirp, guard, wave.astype(np.float32)])


def encode_payload(
    payload: bytes,
    config: ModemConfig | None = None,
    *,
    compress: bool = True,
    passphrase: str | None = None,
) -> np.ndarray:
    cfg = config or ModemConfig()
    body, flags = prepare_payload(payload, compress=compress, passphrase=passphrase)
    raw_frame = encode_frame(Frame(payload=body, flags=flags), cfg)
    return modulate_bytes(raw_frame, cfg)


def _tone_basis(chunk_len: int, cfg: ModemConfig) -> np.ndarray:
    t = np.arange(chunk_len, dtype=np.float64) / cfg.sample_rate
    freqs = np.array(cfg.frequencies, dtype=np.float64)[:, None]
    window = np.hanning(chunk_len)[None, :]
    return np.exp(-2j * np.pi * freqs * t[None, :]) * window


def _demodulate_symbols(
    filtered: np.ndarray,
    start: int,
    count: int,
    cfg: ModemConfig,
) -> np.ndarray | None:
    sps = cfg.samples_per_symbol
    end = start + count * sps
    if start < 0 or end > len(filtered) + sps // 4:
        return None
    if end > len(filtered):
        filtered = np.pad(filtered, (0, end - len(filtered)))

    trim = max(1, sps // 8)
    chunks = filtered[start:end].reshape(count, sps)[:, trim : sps - trim]
    basis = _tone_basis(chunks.shape[1], cfg)
    magnitudes = np.abs(chunks @ basis.T)
    return np.argmax(magnitudes, axis=1)


def _find_chirp_starts(filtered: np.ndarray, cfg: ModemConfig, max_candidates: int = 5) -> list[int]:
    chirp = make_chirp(cfg).astype(np.float64)
    if len(filtered) <= len(chirp):
        return []

    corr = correlate(filtered, chirp, mode="valid", method="fft")
    env = np.abs(hilbert(corr))
    peak_max = float(np.max(env))
    if peak_max <= 1e-4:
        return []

    peaks, props = find_peaks(env, height=peak_max * 0.35, distance=len(chirp))
    candidates = [int(np.argmax(env))]
    if len(peaks) > 0:
        order = np.argsort(props["peak_heights"])[::-1]
        for i in order:
            idx = int(peaks[i])
            if idx not in candidates:
                candidates.append(idx)
    return candidates[:max_candidates]


def demodulate_frame(signal: np.ndarray, config: ModemConfig | None = None) -> Frame | None:
    cfg = config or ModemConfig()
    if signal.ndim > 1:
        signal = signal[:, 0]

    filtered = bandpass_filter(signal.astype(np.float64), cfg)
    hdr_bytes = encoded_header_size(cfg)
    hdr_syms = symbols_for_bytes(hdr_bytes, cfg.bits_per_symbol)
    data_offset = cfg.chirp_samples + cfg.guard_samples

    for chirp_idx in _find_chirp_starts(filtered, cfg):
        data_start = chirp_idx + data_offset
        syms = _demodulate_symbols(filtered, data_start, hdr_syms, cfg)
        if syms is None:
            continue

        raw_hdr = symbols_to_bytes(syms, cfg.bits_per_symbol, hdr_bytes)
        parsed = decode_header(raw_hdr, cfg)
        if parsed is None:
            continue

        flags, seq, total, body_len = parsed
        enc_body_bytes = body_len + 1 + cfg.fec_nsym
        total_bytes = hdr_bytes + enc_body_bytes
        total_syms = symbols_for_bytes(total_bytes, cfg.bits_per_symbol)

        all_syms = _demodulate_symbols(filtered, data_start, total_syms, cfg)
        if all_syms is None:
            continue

        full_bytes = symbols_to_bytes(all_syms, cfg.bits_per_symbol, total_bytes)
        frame = decode_body(full_bytes[hdr_bytes:], flags, seq, total, cfg)
        if frame is not None:
            return frame

    return None


def demodulate(
    signal: np.ndarray,
    config: ModemConfig | None = None,
    *,
    passphrase: str | None = None,
) -> bytes | None:
    frame = demodulate_frame(signal, config)
    if frame is None:
        return None
    return restore_payload(frame.payload, frame.flags, passphrase=passphrase)
