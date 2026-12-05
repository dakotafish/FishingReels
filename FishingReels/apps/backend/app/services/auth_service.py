"""Auth service — owns the unit of work for sign-in, claims, and authorization."""

import uuid
from datetime import UTC, datetime
from urllib.parse import urlsplit

from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.angler import Angler
from app.models.enums import UserType
from app.models.user import AnglerUser, User
from app.repositories.angler import AnglerRepository
from app.repositories.user import UserRepository
from app.integrations.google.oauth import GoogleIdentity
from app.services.slug import generate_unique_slug


class AdminActionError(Exception):
    """An admin operation (CLI) couldn't be applied; the message says why."""


def safe_next_path(next_path: str | None) -> str:
    """Validate a post-login redirect target, falling back to ``/``.

    Only same-origin relative paths are allowed. Reflecting an arbitrary URL
    into the post-auth redirect is a phishing primitive, so ``//host``,
    ``/\\host`` (browsers treat ``\\`` as ``/``), absolute URLs, and anything
    with control characters are rejected.
    """
    if not next_path or not next_path.startswith("/"):
        return "/"
    if next_path.startswith("//") or "\\" in next_path:
        return "/"
    if any(ord(ch) < 0x20 or ord(ch) == 0x7F for ch in next_path):
        return "/"
    parts = urlsplit(next_path)
    if parts.scheme or parts.netloc:
        return "/"
    return next_path


class AuthService:
    def __init__(
        self,
        user_repo: UserRepository,
        angler_repo: AnglerRepository,
        db: AsyncSession,
    ) -> None:
        self.user_repo = user_repo
        self.angler_repo = angler_repo
        self.db = db

    async def sign_in(self, identity: GoogleIdentity) -> User:
        """Upsert the User for a verified Google identity.

        First sign-in also auto-creates the user's Angler profile and claim, all
        in one commit. A unique-constraint race (two concurrent first logins for
        the same ``google_sub``, or a slug collision) is retried once; the retry
        finds the winner's row or picks a fresh slug.
        """
        try:
            return await self._upsert(identity)
        except IntegrityError:
            await self.db.rollback()
            return await self._upsert(identity)

    async def _upsert(self, identity: GoogleIdentity) -> User:
        if identity.email is None:
            # The login grant validates with require_email=True; this is a bug guard.
            raise ValueError("Sign-in identity has no email")
        user = await self.user_repo.get_by_google_sub(identity.sub)
        is_new = user is None
        if user is None:
            user = User(id=uuid.uuid4(), google_sub=identity.sub)
            self.user_repo.add(user)
        # Profile fields track Google on every login; user_type never does. Set
        # before provisioning: the slug lookup autoflushes the pending User.
        user.email = identity.email
        user.email_verified = identity.email_verified
        user.display_name = identity.name
        user.avatar_url = identity.picture
        user.last_login_at = datetime.now(UTC)
        if is_new:
            await self._provision_angler(user, identity)
        await self.db.commit()
        await self.db.refresh(user)
        return user

    async def _provision_angler(self, user: User, identity: GoogleIdentity) -> None:
        display_name = (identity.name or user.email.split("@")[0])[:120]
        slug = await generate_unique_slug(display_name, self.angler_repo.slug_exists)
        # Explicit ids: column defaults only fire at flush, and the link needs both.
        angler = Angler(
            id=uuid.uuid4(),
            display_name=display_name,
            slug=slug,
            avatar_url=identity.picture,
        )
        self.angler_repo.add(angler)
        self.user_repo.add_angler_link(AnglerUser(user_id=user.id, angler_id=angler.id))

    async def get_user(self, user_id: uuid.UUID) -> User | None:
        return await self.user_repo.get(user_id)

    async def get_angler(self, user: User) -> Angler | None:
        return await self.user_repo.get_angler_for_user(user.id)

    async def can_manage(self, user: User, angler: Angler) -> bool:
        """Admins manage every angler; anyone else only the one they claimed."""
        if user.user_type == UserType.admin:
            return True
        return await self.user_repo.owns_angler(user.id, angler.id)

    # --- Admin operations (app/cli.py) ---------------------------------------

    async def make_admin(self, email: str) -> User:
        user = await self._single_user_by_email(email)
        user.user_type = UserType.admin
        await self.db.commit()
        return user

    async def link_angler(self, email: str, slug: str) -> None:
        """Point a user's claim at an existing Angler profile.

        The user must have signed in once, so they'll already hold an
        auto-created profile. That profile is deleted if it's unused (no
        streams or keys); otherwise we refuse rather than orphan a public
        profile — an admin has to resolve that by hand.
        """
        user = await self._single_user_by_email(email)
        angler = await self.angler_repo.get_by_slug(slug)
        if angler is None:
            raise AdminActionError(f"No angler with slug {slug!r}.")
        if await self.user_repo.angler_is_claimed(angler.id):
            raise AdminActionError(f"Angler {slug!r} is already claimed.")

        current = await self.user_repo.get_angler_link(user.id)
        if current is not None:
            if await self.user_repo.angler_has_activity(current.angler_id):
                raise AdminActionError(
                    f"{email}'s current profile has streams or stream keys; "
                    "refusing to discard it."
                )
            old_angler = await self.angler_repo.get(current.angler_id)
            await self.user_repo.delete_angler_link(current)
            if old_angler is not None:
                await self.angler_repo.delete(old_angler)
            # Flush the deletes first: the unit of work runs inserts before
            # deletes, and the new link reuses the unique user_id.
            await self.db.flush()

        self.user_repo.add_angler_link(AnglerUser(user_id=user.id, angler_id=angler.id))
        await self.db.commit()

    async def _single_user_by_email(self, email: str) -> User:
        users = await self.user_repo.list_by_email(email)
        if not users:
            raise AdminActionError(f"No user with email {email!r} (have they signed in?).")
        if len(users) > 1:
            raise AdminActionError(f"Several users share email {email!r}; resolve by hand.")
        return users[0]
