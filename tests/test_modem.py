import unittest

import numpy as np

from fantooth.audio import build_frames, unpack_file_blob
from fantooth.config import ModemConfig
from fantooth.modem import demodulate, demodulate_frame, encode_payload, modulate_bytes
from fantooth.protocol import (
    Frame,
    crc8,
    decode_body,
    decode_header,
    encode_frame,
    encoded_header_size,
    restore_payload,
)


class TestProtocol(unittest.TestCase):
    def test_crc8_deterministic(self):
        self.assertEqual(crc8(b"hello"), crc8(b"hello"))
        self.assertNotEqual(crc8(b"hello"), crc8(b"hellp"))

    def test_reed_solomon_recovers_corrupted_bytes(self):
        cfg = ModemConfig()
        raw = bytearray(encode_frame(Frame(payload=b"FanTooth FEC test"), cfg))
        hdr_len = encoded_header_size(cfg)

        # Flip 1 byte in header and 3 bytes in body (within RS correction capacity)
        raw[2] ^= 0xFF
        raw[hdr_len + 1] ^= 0xAA
        raw[hdr_len + 4] ^= 0x55
        raw[hdr_len + 8] ^= 0xFF

        parsed = decode_header(bytes(raw[:hdr_len]), cfg)
        self.assertIsNotNone(parsed)
        flags, seq, total, _ = parsed
        frame = decode_body(bytes(raw[hdr_len:]), flags, seq, total, cfg)
        self.assertIsNotNone(frame)
        self.assertEqual(frame.payload, b"FanTooth FEC test")


class TestModem(unittest.TestCase):
    def test_mfsk_roundtrips(self):
        payload = b"hello near-ultrasonic world! " * 3
        for tones in (2, 4, 8):
            cfg = ModemConfig(tones=tones)
            wave = encode_payload(payload, cfg)
            self.assertEqual(demodulate(wave, cfg), payload)

    def test_encrypted_roundtrip(self):
        cfg = ModemConfig()
        payload = b"top secret ultrasonic message"
        wave = encode_payload(payload, cfg, passphrase="hunter2")
        self.assertEqual(demodulate(wave, cfg, passphrase="hunter2"), payload)
        with self.assertRaises(Exception):
            demodulate(wave, cfg, passphrase="wrong")

    def test_with_leading_silence_and_noise(self):
        rng = np.random.default_rng(7)
        cfg = ModemConfig()
        payload = b"chirp sync + 8-fsk + rs!"
        wave = encode_payload(payload, cfg)

        lead = np.zeros(2741, dtype=np.float32)
        tail = np.zeros(3000, dtype=np.float32)
        combined = np.concatenate([lead, wave, tail])

        t = np.arange(len(combined)) / cfg.sample_rate
        voice_noise = 0.5 * np.sin(2 * np.pi * 440.0 * t)
        white_noise = rng.normal(0.0, 0.04, size=len(combined))
        noisy = (combined + voice_noise + white_noise).astype(np.float32)

        self.assertEqual(demodulate(noisy, cfg), payload)

    def test_chunked_file_transfer_roundtrip(self):
        cfg = ModemConfig()
        content = b"line of data\n" * 40
        blob = bytes([len(b"test.txt")]) + b"test.txt" + content
        frames = build_frames(blob, compress=False, is_file=True, chunk_size=64, passphrase="k1")
        self.assertGreater(len(frames), 1)

        received: dict[int, bytes] = {}
        flags = 0
        for f in frames:
            wave = modulate_bytes(encode_frame(f, cfg), cfg)
            rx = demodulate_frame(wave, cfg)
            self.assertIsNotNone(rx)
            received[rx.seq] = rx.payload
            flags = rx.flags

        joined = b"".join(received[i] for i in range(len(frames)))
        restored = restore_payload(joined, flags, passphrase="k1")
        name, out_content = unpack_file_blob(restored)
        self.assertEqual(name, "test.txt")
        self.assertEqual(out_content, content)


if __name__ == "__main__":
    unittest.main()
