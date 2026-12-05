import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import GoogleAccountStatus


class GoogleAccountLink(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A user's YouTube grant: the Google account they connected and its tokens.

    One per user. ``google_sub`` may differ from ``User.google_sub`` — the
    connected account can be a Brand Account rather than the one they sign in
    with. Tokens are Fernet ciphertext (``app/core/crypto.py``) and are wiped
    on revoke; the row itself is kept so the UI can show what was connected.
    """

    __tablename__ = "google_account_link"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), unique=True
    )
    google_sub: Mapped[str] = mapped_column(String(255))
    # Brand Accounts may have no email.
    google_email: Mapped[str | None] = mapped_column(String(320))
    # Space-delimited, as Google granted them (may include earlier grants).
    scopes: Mapped[str] = mapped_column(Text)
    access_token_encrypted: Mapped[str | None] = mapped_column(Text)
    refresh_token_encrypted: Mapped[str | None] = mapped_column(Text)
    access_token_expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[GoogleAccountStatus] = mapped_column(
        Enum(
            GoogleAccountStatus,
            name="google_account_status",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        default=GoogleAccountStatus.active,
        server_default=text("'active'"),
    )
    last_refreshed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # lazy="raise": repositories eager-load the channel explicitly.
    channel: Mapped["YouTubeChannel | None"] = relationship(
        back_populates="link", lazy="raise", cascade="all, delete-orphan"
    )

    def mark_revoked(self) -> None:
        """Retire the grant: wipe the tokens and free the channel for another
        user. Keeps the row (and channel details) for display. The channel
        must be loaded."""
        self.status = GoogleAccountStatus.revoked
        self.access_token_encrypted = None
        self.refresh_token_encrypted = None
        self.access_token_expires_at = None
        if self.channel is not None:
            self.channel.active = False


class YouTubeChannel(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """The YouTube channel a link's grant covers. A grant covers exactly one
    channel, so this is 1:1 with ``GoogleAccountLink``.

    ``active`` mirrors ``link.status == active`` so the database can enforce
    "a channel is connected to at most one Castline user at a time" with a
    partial unique index (Postgres can't index across tables). The service that
    changes the link's status is the only writer and sets both together.
    """

    __tablename__ = "youtube_channel"
    __table_args__ = (
        Index(
            "uq_youtube_channel_active_channel_id",
            "youtube_channel_id",
            unique=True,
            postgresql_where=text("active"),
        ),
    )

    link_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("google_account_link.id", ondelete="CASCADE"), unique=True
    )
    youtube_channel_id: Mapped[str] = mapped_column(String(64))  # "UC…"
    title: Mapped[str] = mapped_column(String(255))
    thumbnail_url: Mapped[str | None] = mapped_column(String(2048))
    active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    # Pre-flight result: can this channel go live? NULL = not yet known.
    live_enabled: Mapped[bool | None] = mapped_column(Boolean)
    # When live_enabled was last *confirmed* (an unknown probe result doesn't
    # update it).
    live_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    link: Mapped[GoogleAccountLink] = relationship(back_populates="channel", lazy="raise")
