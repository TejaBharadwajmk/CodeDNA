import os

from cryptography.fernet import Fernet, InvalidToken


class EncryptionConfigError(RuntimeError):
    """Raised when CODEDNA_ENCRYPTION_KEY is missing or malformed."""


class EncryptionError(ValueError):
    """Raised when ciphertext decryption or authentication fails."""


def _get_fernet() -> Fernet:
    raw_key = os.getenv("CODEDNA_ENCRYPTION_KEY", "").strip()
    if not raw_key:
        raise EncryptionConfigError("CODEDNA_ENCRYPTION_KEY is not configured")
    try:
        return Fernet(raw_key.encode("utf-8"))
    except Exception as exc:
        raise EncryptionConfigError("CODEDNA_ENCRYPTION_KEY is invalid; expected a 32-byte URL-safe base64 Fernet key") from exc


def encrypt_secret(plaintext: str) -> str:
    """Encrypt a sensitive credential using authenticated Fernet encryption (AES-128-CBC + HMAC-SHA256)."""
    if not isinstance(plaintext, str) or not plaintext:
        raise ValueError("Plaintext secret must be a non-empty string")
    fernet = _get_fernet()
    return fernet.encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    """Decrypt and authenticate a stored credential; fails on tampering or wrong key."""
    if not isinstance(ciphertext, str) or not ciphertext:
        raise EncryptionError("Ciphertext must be a non-empty string")
    fernet = _get_fernet()
    try:
        return fernet.decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise EncryptionError("Credential decryption failed: invalid key or tampered ciphertext") from exc
