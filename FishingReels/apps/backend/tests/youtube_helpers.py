"""Builders for YouTube-integration service tests (Google faked by FakeGoogle)."""

from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_token_cipher
from app.core.config import settings
from app.integrations.google.grants import youtube_grant
from app.integrations.google.oauth import GoogleOAuthClient
from app.integrations.google.youtube import YouTubeApiClient
from app.repositories.google_account import GoogleAccountLinkRepository
from app.repositories.user import UserRepository
from app.services.google_token_provider import GoogleTokenProvider
from app.services.youtube_integration_service import YouTubeIntegrationService
from tests.google_fakes import FakeGoogle


def build_token_provider(db: AsyncSession, fake: FakeGoogle) -> GoogleTokenProvider:
    return GoogleTokenProvider(
        repo=GoogleAccountLinkRepository(db),
        oauth=_oauth(fake),
        cipher=get_token_cipher(),
        db=db,
    )


def build_service(db: AsyncSession, fake: FakeGoogle) -> YouTubeIntegrationService:
    return YouTubeIntegrationService(
        repo=GoogleAccountLinkRepository(db),
        user_repo=UserRepository(db),
        oauth=_oauth(fake),
        youtube=YouTubeApiClient(fake.http_client()),
        tokens=build_token_provider(db, fake),
        grant=youtube_grant(settings.youtube_redirect_uri),
        db=db,
    )


def _oauth(fake: FakeGoogle) -> GoogleOAuthClient:
    return GoogleOAuthClient(
        fake.http_client(),
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
    )
