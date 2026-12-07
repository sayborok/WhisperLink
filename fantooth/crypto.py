import hashlib
import os

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

NONCE_SIZE = 12


def _derive_key(passphrase: str) -> bytes:
    return hashlib.sha256(passphrase.encode("utf-8")).digest()


def encrypt(data: bytes, passphrase: str) -> bytes:
    nonce = os.urandom(NONCE_SIZE)
    aes = AESGCM(_derive_key(passphrase))
    return nonce + aes.encrypt(nonce, data, None)


def decrypt(blob: bytes, passphrase: str) -> bytes:
    if len(blob) <= NONCE_SIZE:
        raise ValueError("Ciphertext too short")
    nonce, ciphertext = blob[:NONCE_SIZE], blob[NONCE_SIZE:]
    aes = AESGCM(_derive_key(passphrase))
    return aes.decrypt(nonce, ciphertext, None)
