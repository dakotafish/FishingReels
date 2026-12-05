from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict

# Deliberately no token fields anywhere in this module: the response schemas
# are the boundary that keeps ciphertext (let alone tokens) off the wire.


class YouTubeChannelRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    youtube_channel_id: str
    title: str
    thumbnail_url: str | None
    live_enabled: bool | None
    live_checked_at: datetime | None


class YouTubeIntegrationRead(BaseModel):
    status: Literal["not_connected", "connected", "revoked"]
    google_email: str | None
    channel: YouTubeChannelRead | None
