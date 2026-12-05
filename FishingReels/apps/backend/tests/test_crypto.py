"""TokenCipher — Fernet round-trip and key rotation."""

import pytest
from cryptography.fernet import Fernet

from app.core.crypto import TokenCipher, TokenDecryptionError


def _key() -> str:
    return Fernet.generate_key().decode()


def test_round_trip_and_ciphertext_differs_from_plaintext():
    cipher = TokenCipher([_key()])
    ciphertext = cipher.encrypt("ya29.secret")
    assert ciphertext != "ya29.secret"
    assert "ya29" not in ciphertext
    assert cipher.decrypt(ciphertext) == "ya29.secret"


def test_old_key_still_decrypts_after_rotation():
    old, new = _key(), _key()
    ciphertext = TokenCipher([old]).encrypt("refresh")
    rotated = TokenCipher([new, old])
    assert rotated.decrypt(ciphertext) == "refresh"
    # New ciphertext uses the new primary key.
    assert TokenCipher([new]).decrypt(rotated.encrypt("x")) == "x"


def test_wrong_key_raises_decryption_error():
    ciphertext = TokenCipher([_key()]).encrypt("x")
    with pytest.raises(TokenDecryptionError):
        TokenCipher([_key()]).decrypt(ciphertext)


def test_needs_a_key():
    with pytest.raises(ValueError):
        TokenCipher([])
