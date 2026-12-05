import uuid
from collections.abc import AsyncIterator
from typing import Annotated

import httpx
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.core.db import get_session
from app.models.angler import Angler
from app.models.enums import UserType
from app.models.user import User
from app.repositories.angler import AnglerRepository
from app.repositories.stream import StreamRepository
from app.repositories.stream_key import StreamKeyRepository
from app.repositories.user import UserRepository
from app.services.angler_service import AnglerService
from app.services.auth_service import AuthService
from app.services.google_oauth import GoogleOAuthClient
from app.services.stream_key_service import StreamKeyService
from app.services.stream_service import StreamService

get_db = get_session


def get_angler_repository(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AnglerRepository:
    return AnglerRepository(db)


def get_angler_service(
    repo: Annotated[AnglerRepository, Depends(get_angler_repository)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AnglerService:
    # FastAPI caches get_db within a request, so repo.db and service.db are the
    # same session — one unit of work per request.
    return AnglerService(repo=repo, db=db)


def get_stream_key_repository(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StreamKeyRepository:
    return StreamKeyRepository(db)


def get_stream_repository(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StreamRepository:
    return StreamRepository(db)


def get_stream_key_service(
    repo: Annotated[StreamKeyRepository, Depends(get_stream_key_repository)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StreamKeyService:
    return StreamKeyService(repo=repo, db=db)


def get_stream_service(
    stream_repo: Annotated[StreamRepository, Depends(get_stream_repository)],
    key_repo: Annotated[StreamKeyRepository, Depends(get_stream_key_repository)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> StreamService:
    return StreamService(stream_repo=stream_repo, key_repo=key_repo, db=db)


def get_user_repository(
    db: Annotated[AsyncSession, Depends(get_db)],
) -> UserRepository:
    return UserRepository(db)


def get_auth_service(
    user_repo: Annotated[UserRepository, Depends(get_user_repository)],
    angler_repo: Annotated[AnglerRepository, Depends(get_angler_repository)],
    db: Annotated[AsyncSession, Depends(get_db)],
) -> AuthService:
    return AuthService(user_repo=user_repo, angler_repo=angler_repo, db=db)


async def get_http_client() -> AsyncIterator[httpx.AsyncClient]:
    """Outbound HTTP client, one per request. Tests override this with an
    ``httpx.MockTransport``-backed client so nothing reaches the network."""
    async with httpx.AsyncClient(timeout=10) as client:
        yield client


def get_google_oauth_client(
    http: Annotated[httpx.AsyncClient, Depends(get_http_client)],
) -> GoogleOAuthClient:
    return GoogleOAuthClient(
        http,
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        redirect_uri=settings.google_redirect_uri,
    )


# --- Authentication / authorization ------------------------------------------


async def get_current_user_optional(
    request: Request,
    auth: Annotated[AuthService, Depends(get_auth_service)],
) -> User | None:
    """The signed-in User, or None. A cookie naming a deleted user (or junk)
    reads as anonymous."""
    raw_id = request.session.get("user_id")
    if not raw_id:
        return None
    try:
        user_id = uuid.UUID(raw_id)
    except (TypeError, ValueError):
        return None
    return await auth.get_user(user_id)


async def get_current_user(
    user: Annotated[User | None, Depends(get_current_user_optional)],
) -> User:
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, detail="Not authenticated")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def require_admin(user: CurrentUser) -> User:
    if user.user_type != UserType.admin:
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Admin only")
    return user


AdminUser = Annotated[User, Depends(require_admin)]


async def get_managed_angler(
    slug: str,
    user: CurrentUser,
    angler_service: Annotated[AnglerService, Depends(get_angler_service)],
    auth: Annotated[AuthService, Depends(get_auth_service)],
) -> Angler:
    """The angler named by the ``{slug}`` path param, if the caller may manage
    it (owner or admin). Anonymous → 401, unknown slug → 404, other → 403."""
    angler = await angler_service.get_by_slug(slug)
    if angler is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, detail="Angler not found")
    if not await auth.can_manage(user, angler):
        raise HTTPException(status.HTTP_403_FORBIDDEN, detail="Not your angler")
    return angler


ManagedAngler = Annotated[Angler, Depends(get_managed_angler)]
