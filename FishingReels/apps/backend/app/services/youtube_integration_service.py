"""Connecting, inspecting and disconnecting a user's YouTube channel."""

import uuid
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.google.grants import YOUTUBE_SCOPE
from app.integrations.google.oauth import GoogleIdentity, GoogleOAuthClient, GrantSpec, TokenSet
from app.integrations.google.youtube import YouTubeApiClient, YouTubeChannelInfo
from app.models.enums import GoogleAccountStatus
from app.models.google_account import GoogleAccountLink, YouTubeChannel
from app.models.user import User
from app.repositories.google_account import GoogleAccountLinkRepository
from app.repositories.user import UserRepository
from app.services.google_token_provider import GoogleTokenProvider
from app.services.youtube_errors import (
    ConnectRejected,
    NoAnglerProfile,
    NotConnected,
    YouTubeErrorCode,
)


class YouTubeIntegrationService:
    def __init__(
        self,
        *,
        repo: GoogleAccountLinkRepository,
        user_repo: UserRepository,
        oauth: GoogleOAuthClient,
        youtube: YouTubeApiClient,
        tokens: GoogleTokenProvider,
        grant: GrantSpec,
        db: AsyncSession,
    ) -> None:
        self.repo = repo
        self.user_repo = user_repo
        self.oauth = oauth
        self.youtube = youtube
        self.tokens = tokens
        self.grant = grant
        self.db = db

    async def ensure_eligible(self, user: User) -> None:
        """Only users with a claimed angler profile can connect YouTube."""
        if await self.user_repo.get_angler_for_user(user.id) is None:
            raise NoAnglerProfile()

    def authorization_url(self, *, state: str, code_challenge: str) -> str:
        return self.oauth.authorize_url(self.grant, state=state, code_challenge=code_challenge)

    async def get_link(self, user: User) -> GoogleAccountLink | None:
        return await self.repo.get_for_user(user.id)

    async def connect(self, user: User, code: str, code_verifier: str) -> GoogleAccountLink:
        """Finish the consent flow: validate the grant, find the channel, store
        the encrypted tokens. Every Google call happens before any DB write.

        Raises ``ConnectRejected`` / ``NoAnglerProfile`` (with a ``code``), or
        a ``GoogleError`` if Google rejects the code or can't be reached.
        """
        await self.ensure_eligible(user)
        # Capture now: a rollback below expires ORM objects, and touching an
        # expired attribute would need implicit (async-forbidden) IO.
        user_id = user.id
        tokens = await self.oauth.exchange_code(self.grant, code, code_verifier)
        if tokens.refresh_token is None:
            raise ConnectRejected(YouTubeErrorCode.no_refresh_token)
        # Scopes can be unticked on the consent screen; the granted set may also
        # include earlier grants (include_granted_scopes), so test membership.
        if YOUTUBE_SCOPE not in tokens.scopes:
            raise ConnectRejected(YouTubeErrorCode.missing_scope)
        identity = self.oauth.identity_from(tokens, require_email=False)

        channels = await self.youtube.my_channels(tokens.access_token)
        if not channels:
            raise ConnectRejected(YouTubeErrorCode.no_channel)
        channel = channels[0]  # a grant covers exactly one channel
        live = await self.youtube.live_enabled(tokens.access_token)

        # A unique constraint can fire if we race another writer: another user
        # claiming the channel (partial unique index) or this user connecting
        # twice at once (user_id). Re-check ownership and retry once.
        for _ in range(2):
            await self._ensure_channel_free(user_id, channel.channel_id)
            try:
                return await self._save(user_id, identity, tokens, channel, live)
            except IntegrityError:
                await self.db.rollback()
        raise ConnectRejected(YouTubeErrorCode.failed)

    async def disconnect(self, user: User) -> None:
        """Revoke at Google (best-effort), wipe tokens, keep the row. Idempotent.
        Locks the row so a concurrent token refresh can't write tokens back."""
        link = await self.repo.get_for_user(user.id, for_update=True)
        if link is None or link.status == GoogleAccountStatus.revoked:
            await self.db.commit()  # release the lock
            return
        await self.tokens.revoke(link)
        await self.db.commit()

    async def check_live(self, user: User) -> GoogleAccountLink:
        """Re-probe whether the channel can live stream. An unknown result
        leaves the stored answer alone. Raises ``NotConnected``."""
        link = await self.repo.get_for_user(user.id)
        if link is None or link.channel is None:
            raise NotConnected()
        access_token = await self.tokens.get_valid_access_token(link)
        live = await self.youtube.live_enabled(access_token)
        if live is not None:
            link.channel.live_enabled = live
            link.channel.live_checked_at = datetime.now(UTC)
            await self.db.commit()
        return link

    async def _ensure_channel_free(self, user_id: uuid.UUID, youtube_channel_id: str) -> None:
        owner = await self.repo.active_channel_owner(youtube_channel_id)
        if owner is not None and owner != user_id:
            raise ConnectRejected(YouTubeErrorCode.channel_in_use)

    async def _save(
        self,
        user_id: uuid.UUID,
        identity: GoogleIdentity,
        tokens: TokenSet,
        info: YouTubeChannelInfo,
        live: bool | None,
    ) -> GoogleAccountLink:
        """Upsert the user's link + channel from a fresh grant, and commit."""
        link = await self.repo.get_for_user(user_id)
        if link is None:
            link = GoogleAccountLink(id=uuid.uuid4(), user_id=user_id, channel=None)
            self.repo.add(link)

        link.google_sub = identity.sub
        link.google_email = identity.email
        link.scopes = " ".join(sorted(tokens.scopes))
        link.status = GoogleAccountStatus.active
        self.tokens.store(link, tokens)

        channel = link.channel
        if channel is None or channel.youtube_channel_id != info.channel_id:
            # New or different channel: start its live pre-flight from scratch.
            if channel is None:
                channel = YouTubeChannel(id=uuid.uuid4())
                link.channel = channel
            channel.youtube_channel_id = info.channel_id
            channel.live_enabled = None
            channel.live_checked_at = None
        channel.title = info.title
        channel.thumbnail_url = info.thumbnail_url
        channel.active = True
        if live is not None:
            channel.live_enabled = live
            channel.live_checked_at = datetime.now(UTC)

        await self.db.commit()
        return link
