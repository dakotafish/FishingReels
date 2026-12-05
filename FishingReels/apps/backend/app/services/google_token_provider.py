"""Owns a YouTube grant's tokens: hands out valid access tokens (refreshing
lazily), stores fresh ones, and revokes them.

The one thing phase 3 (simulcast) needs from the integration, kept apart from
connect/disconnect so it can depend on just this. Nothing else decrypts or
writes the token columns.
"""

import logging
from datetime import UTC, datetime, timedelta

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.crypto import TokenCipher, TokenDecryptionError
from app.integrations.google.errors import GrantRevoked
from app.integrations.google.oauth import GoogleOAuthClient, TokenSet
from app.models.enums import GoogleAccountStatus
from app.models.google_account import GoogleAccountLink
from app.repositories.google_account import GoogleAccountLinkRepository
from app.services.youtube_errors import NotConnected

logger = logging.getLogger(__name__)

# Refresh this long before expiry so a token can't lapse mid-request.
EXPIRY_SKEW = timedelta(seconds=60)


class GoogleTokenProvider:
    def __init__(
        self,
        *,
        repo: GoogleAccountLinkRepository,
        oauth: GoogleOAuthClient,
        cipher: TokenCipher,
        db: AsyncSession,
    ) -> None:
        self.repo = repo
        self.oauth = oauth
        self.cipher = cipher
        self.db = db

    async def get_valid_access_token(self, link: GoogleAccountLink) -> str:
        """A non-expiring-soon access token for ``link`` (loaded through
        ``GoogleAccountLinkRepository``, so its channel is loaded).

        Raises ``NotConnected`` if the grant is unusable. When Google reports
        the refresh token dead, or the tokens can't be decrypted, the link is
        marked revoked and **committed before raising**, so a caller's rollback
        can't undo it. ``GoogleError``s other than a dead grant propagate
        untouched and leave the link as it was.
        """
        token = await self._fresh_token(link)
        if token is not None:
            return token

        # Double-checked under a row lock: a concurrent request may have
        # refreshed while we waited, and Google needn't see two refreshes.
        locked = await self.repo.get_for_user(link.user_id, for_update=True)
        if locked is None:
            raise NotConnected()
        token = await self._fresh_token(locked)
        if token is not None:
            await self.db.commit()  # release the lock
            return token

        refresh_token = await self._decrypt(locked, locked.refresh_token_encrypted)
        try:
            tokens = await self.oauth.refresh(refresh_token)
        except GrantRevoked:
            await self._revoke_locally(locked)
            raise NotConnected() from None
        self.store(locked, tokens)
        await self.db.commit()
        return tokens.access_token

    def store(self, link: GoogleAccountLink, tokens: TokenSet) -> None:
        """Stage ``tokens`` on ``link``, encrypted. Keeps the stored refresh
        token unless Google issued a new one. The caller commits."""
        link.access_token_encrypted = self.cipher.encrypt(tokens.access_token)
        link.access_token_expires_at = tokens.expires_at
        if tokens.refresh_token is not None:
            link.refresh_token_encrypted = self.cipher.encrypt(tokens.refresh_token)
        link.last_refreshed_at = datetime.now(UTC)

    async def revoke(self, link: GoogleAccountLink) -> None:
        """Revoke the grant at Google (best-effort) and stage the link as
        revoked. The caller commits."""
        if link.refresh_token_encrypted is not None:
            try:
                refresh_token = self.cipher.decrypt(link.refresh_token_encrypted)
            except TokenDecryptionError:
                refresh_token = None  # can't revoke what we can't read
            if refresh_token is None or not await self.oauth.revoke(refresh_token):
                logger.warning("Google revoke failed for link %s; revoked locally only", link.id)
        link.mark_revoked()

    async def _fresh_token(self, link: GoogleAccountLink) -> str | None:
        """The stored access token if still good; None if a refresh is needed.
        Raises ``NotConnected`` if the grant is unusable."""
        if link.status != GoogleAccountStatus.active or link.refresh_token_encrypted is None:
            raise NotConnected()
        if (
            link.access_token_encrypted is not None
            and link.access_token_expires_at is not None
            and link.access_token_expires_at - EXPIRY_SKEW > datetime.now(UTC)
        ):
            return await self._decrypt(link, link.access_token_encrypted)
        return None

    async def _decrypt(self, link: GoogleAccountLink, ciphertext: str | None) -> str:
        try:
            if ciphertext is None:
                raise TokenDecryptionError("No token stored")
            return self.cipher.decrypt(ciphertext)
        except TokenDecryptionError:
            # Unreadable under every configured key (one was dropped): the
            # grant can never work again, so send the user to reconnect
            # rather than fail on every call.
            logger.error("Undecryptable tokens on link %s; marking revoked", link.id)
            await self._revoke_locally(link)
            raise NotConnected() from None

    async def _revoke_locally(self, link: GoogleAccountLink) -> None:
        link.mark_revoked()
        await self.db.commit()
