from app.auth import secrets as secret_store


def test_encrypt_decrypt_roundtrip() -> None:
    cipher = secret_store.encrypt("super-secret-api-key")
    assert cipher != "super-secret-api-key"
    assert secret_store.decrypt(cipher) == "super-secret-api-key"


def test_decrypt_rejects_garbage() -> None:
    import pytest
    with pytest.raises(secret_store.SecretError):
        secret_store.decrypt("this-is-not-valid-fernet")
