import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import Boolean, DateTime, Enum, ForeignKey, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDPrimaryKeyMixin
from app.models.enums import UserType

if TYPE_CHECKING:
    from app.models.angler import Angler


class User(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """A login, backed by a Google account.

    ``google_sub`` (the OIDC subject) is the identity anchor — never ``email``,
    which Google allows to change and which can be recycled across Workspace
    domains. Matching on email is an account-takeover vector; it's stored for
    display and contact only.

    Note: ``user`` is a reserved word in Postgres — quote it (``"user"``) in
    raw SQL. SQLAlchemy quotes it automatically.
    """

    __tablename__ = "user"

    google_sub: Mapped[str] = mapped_column(String(255), unique=True)
    email: Mapped[str] = mapped_column(String(320))
    email_verified: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=text("false")
    )
    display_name: Mapped[str | None] = mapped_column(String(120))
    avatar_url: Mapped[str | None] = mapped_column(String(2048))
    user_type: Mapped[UserType] = mapped_column(
        Enum(
            UserType,
            name="user_type",
            values_callable=lambda enum_cls: [member.value for member in enum_cls],
        ),
        default=UserType.angler,
        server_default=text("'angler'"),
    )
    last_login_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class AnglerUser(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    """Link table: the one User who has claimed an Angler profile.

    Both FKs are unique, so the claim is strictly 1:1 — a user owns at most one
    angler and an angler is owned by at most one user.
    """

    __tablename__ = "angler_user"

    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), unique=True
    )
    angler_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("angler.id", ondelete="CASCADE"), unique=True
    )

    # lazy="raise" so async code can never trip implicit IO — repositories must
    # eager-load (selectinload) anything they intend to traverse.
    user: Mapped["User"] = relationship(lazy="raise")
    angler: Mapped["Angler"] = relationship(lazy="raise")
