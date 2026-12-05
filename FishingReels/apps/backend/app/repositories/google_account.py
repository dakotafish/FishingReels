import uuid

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.models.google_account import GoogleAccountLink, YouTubeChannel
from app.repositories.base import BaseRepository


class GoogleAccountLinkRepository(BaseRepository[GoogleAccountLink]):
    """The YouTube-grant aggregate: a link and its channel, always loaded together."""

    model = GoogleAccountLink

    async def get_for_user(
        self, user_id: uuid.UUID, *, for_update: bool = False
    ) -> GoogleAccountLink | None:
        """The user's link with its channel loaded. ``for_update`` takes a row
        lock (held until the service commits) and re-reads the row, so a
        concurrent writer's changes are seen."""
        stmt = (
            select(GoogleAccountLink)
            .where(GoogleAccountLink.user_id == user_id)
            .options(selectinload(GoogleAccountLink.channel))
        )
        if for_update:
            stmt = stmt.with_for_update(of=GoogleAccountLink).execution_options(
                populate_existing=True
            )
        return await self.db.scalar(stmt)

    async def active_channel_owner(self, youtube_channel_id: str) -> uuid.UUID | None:
        """The user currently holding ``youtube_channel_id`` on an active link."""
        return await self.db.scalar(
            select(GoogleAccountLink.user_id)
            .join(YouTubeChannel, YouTubeChannel.link_id == GoogleAccountLink.id)
            .where(
                YouTubeChannel.youtube_channel_id == youtube_channel_id,
                YouTubeChannel.active.is_(True),
            )
        )
