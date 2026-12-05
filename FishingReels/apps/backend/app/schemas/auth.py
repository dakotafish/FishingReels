import uuid

from pydantic import BaseModel, ConfigDict

from app.models.enums import UserType
from app.schemas.angler import AnglerRead


class UserRead(BaseModel):
    # google_sub is deliberately absent — it's an identity anchor, not
    # something the browser needs.
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: str
    display_name: str | None
    avatar_url: str | None
    user_type: UserType


class MeRead(BaseModel):
    user: UserRead
    # The claimed Angler profile, or null if the user hasn't got one.
    angler: AnglerRead | None
