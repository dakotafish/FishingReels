import uuid

from sqlalchemy import exists, select

from app.models.angler import Angler
from app.models.stream import AnglerStream
from app.models.stream_key import AnglerStreamKey
from app.models.user import AnglerUser, User
from app.repositories.base import BaseRepository


class UserRepository(BaseRepository[User]):
    """Bespoke queries for users and their angler claim (AnglerUser)."""

    model = User

    def add_angler_link(self, link: AnglerUser) -> None:
        """Stage a user<->angler claim for insertion."""
        self.db.add(link)

    async def delete_angler_link(self, link: AnglerUser) -> None:
        """Stage a claim for deletion."""
        await self.db.delete(link)

    async def get_by_google_sub(self, google_sub: str) -> User | None:
        return await self.db.scalar(select(User).where(User.google_sub == google_sub))

    async def list_by_email(self, email: str) -> list[User]:
        """Admin tooling only — email is never an identity key at login."""
        result = await self.db.scalars(select(User).where(User.email == email))
        return list(result.all())

    async def get_angler_link(self, user_id: uuid.UUID) -> AnglerUser | None:
        return await self.db.scalar(
            select(AnglerUser).where(AnglerUser.user_id == user_id)
        )

    async def get_angler_for_user(self, user_id: uuid.UUID) -> Angler | None:
        return await self.db.scalar(
            select(Angler)
            .join(AnglerUser, AnglerUser.angler_id == Angler.id)
            .where(AnglerUser.user_id == user_id)
        )

    async def angler_is_claimed(self, angler_id: uuid.UUID) -> bool:
        return bool(
            await self.db.scalar(
                select(exists().where(AnglerUser.angler_id == angler_id))
            )
        )

    async def owns_angler(self, user_id: uuid.UUID, angler_id: uuid.UUID) -> bool:
        return bool(
            await self.db.scalar(
                select(
                    exists().where(
                        AnglerUser.user_id == user_id,
                        AnglerUser.angler_id == angler_id,
                    )
                )
            )
        )

    async def angler_has_activity(self, angler_id: uuid.UUID) -> bool:
        """Whether an angler has any streams or stream keys — i.e. whether it's
        safe to discard as an unused auto-created profile."""
        return bool(
            await self.db.scalar(
                select(
                    exists().where(AnglerStream.angler_id == angler_id)
                    | exists().where(AnglerStreamKey.angler_id == angler_id)
                )
            )
        )
