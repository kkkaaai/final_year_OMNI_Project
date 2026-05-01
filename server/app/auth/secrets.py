"""
Symmetric encryption for integration credentials at rest.

Each integration's `auth_value` (API key, OAuth token, etc.) is Fernet-
encrypted with the app-level key. Rotating the key invalidates every
stored secret — acceptable since integrations can always be re-added.
"""

from cryptography.fernet import Fernet, InvalidToken

from app.config import settings


class SecretError(RuntimeError):
    pass


def _cipher() -> Fernet:
    try:
        return Fernet(settings.integrations_secret_key.encode())
    except (ValueError, TypeError) as exc:
        raise SecretError(f"invalid INTEGRATIONS_SECRET_KEY: {exc}") from exc


def encrypt(plaintext: str) -> str:
    return _cipher().encrypt(plaintext.encode("utf-8")).decode("utf-8")


def decrypt(ciphertext: str) -> str:
    try:
        return _cipher().decrypt(ciphertext.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise SecretError("ciphertext failed to decrypt — key rotated?") from exc
