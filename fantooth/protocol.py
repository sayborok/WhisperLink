import zlib
from dataclasses import dataclass

from reedsolo import RSCodec, ReedSolomonError

from .config import ModemConfig
from .crypto import decrypt, encrypt

MAGIC = 0xFA
FLAG_COMPRESSED = 0x01
FLAG_ENCRYPTED = 0x02
FLAG_FILE = 0x04

RAW_HEADER_SIZE = 5  # magic, flags, seq, total, body_len
MAX_BODY_SIZE = 200


@dataclass(frozen=True)
class Frame:
    payload: bytes
    seq: int = 0
    total: int = 1
    flags: int = 0

    @property
    def is_file(self) -> bool:
        return bool(self.flags & FLAG_FILE)


def crc8(data: bytes) -> int:
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 0x80:
                crc = ((crc << 1) ^ 0x07) & 0xFF
            else:
                crc = (crc << 1) & 0xFF
    return crc


def prepare_payload(
    data: bytes,
    *,
    compress: bool = True,
    passphrase: str | None = None,
    is_file: bool = False,
) -> tuple[bytes, int]:
    flags = FLAG_FILE if is_file else 0
    out = data

    if compress:
        compressed = zlib.compress(out, level=9)
        if len(compressed) < len(out):
            out = compressed
            flags |= FLAG_COMPRESSED

    if passphrase:
        out = encrypt(out, passphrase)
        flags |= FLAG_ENCRYPTED

    return out, flags


def restore_payload(data: bytes, flags: int, passphrase: str | None = None) -> bytes:
    out = data
    if flags & FLAG_ENCRYPTED:
        if not passphrase:
            raise ValueError("Encrypted frame received without --key")
        out = decrypt(out, passphrase)
    if flags & FLAG_COMPRESSED:
        out = zlib.decompress(out)
    return out


def encoded_header_size(config: ModemConfig) -> int:
    return RAW_HEADER_SIZE + config.header_fec_nsym


def encode_frame(frame: Frame, config: ModemConfig | None = None) -> bytes:
    cfg = config or ModemConfig()
    if len(frame.payload) > MAX_BODY_SIZE:
        raise ValueError(f"Frame body exceeds {MAX_BODY_SIZE} bytes")

    raw_header = bytes([MAGIC, frame.flags, frame.seq, frame.total, len(frame.payload)])
    header_rs = RSCodec(cfg.header_fec_nsym)
    body_rs = RSCodec(cfg.fec_nsym)

    enc_header = bytes(header_rs.encode(raw_header))
    body_with_crc = frame.payload + bytes([crc8(frame.payload)])
    enc_body = bytes(body_rs.encode(body_with_crc))
    return enc_header + enc_body


def decode_header(raw: bytes, config: ModemConfig | None = None) -> tuple[int, int, int, int] | None:
    cfg = config or ModemConfig()
    header_rs = RSCodec(cfg.header_fec_nsym)
    try:
        decoded = bytes(header_rs.decode(raw)[0])
    except ReedSolomonError:
        return None

    if len(decoded) != RAW_HEADER_SIZE or decoded[0] != MAGIC:
        return None
    flags, seq, total, body_len = decoded[1], decoded[2], decoded[3], decoded[4]
    if total == 0 or seq >= total or body_len > MAX_BODY_SIZE:
        return None
    return flags, seq, total, body_len


def decode_body(
    raw: bytes,
    flags: int,
    seq: int,
    total: int,
    config: ModemConfig | None = None,
) -> Frame | None:
    cfg = config or ModemConfig()
    body_rs = RSCodec(cfg.fec_nsym)
    try:
        decoded = bytes(body_rs.decode(raw)[0])
    except ReedSolomonError:
        return None

    if len(decoded) < 1:
        return None
    payload, rx_crc = decoded[:-1], decoded[-1]
    if crc8(payload) != rx_crc:
        return None
    return Frame(payload=payload, seq=seq, total=total, flags=flags)
