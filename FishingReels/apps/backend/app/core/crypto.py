"""Symmetric encryption for secrets at rest (OAuth tokens).

``MultiFernet`` over one or more keys: the first key encrypts, every key is
tried on decrypt, so a key is rotated by prepending a new one and keeping the
old until existing ciphertext has been rewritten (``MultiFernet.rotate``, when
a re-encryption job is needed).
"""

from collections.abc import Sequence

from cryptography.fernet import Fernet, InvalidToken, MultiFernet


class TokenDecryptionError(Exception):
    """Ciphertext didn't decrypt under any configured key (wrong or rotated-out
    key, or corrupted data). An operational fault, not a user-facing one."""


class TokenCipher:
    def __init__(self, keys: Sequence[str]) -> None:
        if not keys:
            raise ValueError("TokenCipher needs at least one key")
        self._fernet = MultiFernet([Fernet(key) for key in keys])

    def encrypt(self, plaintext: str) -> str:
        return self._fernet.encrypt(plaintext.encode()).decode()

    def decrypt(self, ciphertext: str) -> str:
        try:
            return self._fernet.decrypt(ciphertext.encode()).decode()
        except InvalidToken as exc:
            raise TokenDecryptionError("Could not decrypt token") from exc
