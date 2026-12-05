"""Connect a user's YouTube channel (a second, offline OAuth grant).

``/connect`` and ``/callback`` are browser navigations, kept out of the OpenAPI
schema like sign-in's. Callback outcomes redirect to the settings page with
``?youtube=connected`` or ``?youtube_error=<code>`` (codes:
``app/services/youtube_errors.py``). Unlike sign-in, the callback must never
clear the session — the user is already signed in.
"""

from urllib.parse import urlencode

from fastapi import APIRouter, HTTPException, Request, Response, status
from fastapi.responses import RedirectResponse

from app.api.deps import CurrentUser, OptionalUser, YouTubeService
from app.api.oauth_state import OAuthFlowState
from app.integrations.google.errors import GoogleError
from app.models.enums import GoogleAccountStatus
from app.models.google_account import GoogleAccountLink
from app.schemas.youtube_integration import YouTubeChannelRead, YouTubeIntegrationRead
from app.services.youtube_errors import (
    NoAnglerProfile,
    NotConnected,
    YouTubeErrorCode,
    YouTubeIntegrationError,
)

router = APIRouter(prefix="/integrations/youtube", tags=["integrations"])

# JSON endpoints report domain errors as {"detail": <code>} with these statuses.
_HTTP_STATUS: dict[type[YouTubeIntegrationError], int] = {
    NoAnglerProfile: status.HTTP_403_FORBIDDEN,
    NotConnected: status.HTTP_409_CONFLICT,
}


def _connect_flow(request: Request) -> OAuthFlowState:
    return OAuthFlowState(request.session, purpose="youtube_connect")


def _to_settings(**params: str) -> RedirectResponse:
    return RedirectResponse(f"/settings?{urlencode(params)}", status.HTTP_302_FOUND)


def _error(code: str) -> RedirectResponse:
    return _to_settings(youtube_error=code)


def _read(link: GoogleAccountLink | None) -> YouTubeIntegrationRead:
    if link is None:
        return YouTubeIntegrationRead(status="not_connected", google_email=None, channel=None)
    return YouTubeIntegrationRead(
        status="connected" if link.status == GoogleAccountStatus.active else "revoked",
        google_email=link.google_email,
        channel=YouTubeChannelRead.model_validate(link.channel) if link.channel else None,
    )


@router.get("", response_model=YouTubeIntegrationRead)
async def get_integration(user: CurrentUser, service: YouTubeService) -> YouTubeIntegrationRead:
    return _read(await service.get_link(user))


@router.delete("", status_code=status.HTTP_204_NO_CONTENT)
async def disconnect(user: CurrentUser, service: YouTubeService) -> Response:
    await service.disconnect(user)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/live-check", response_model=YouTubeIntegrationRead)
async def check_live(user: CurrentUser, service: YouTubeService) -> YouTubeIntegrationRead:
    try:
        return _read(await service.check_live(user))
    except YouTubeIntegrationError as exc:
        raise HTTPException(_HTTP_STATUS.get(type(exc), 400), detail=exc.code) from None
    except GoogleError:
        raise HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, detail="google_unavailable") from None


@router.get("/connect", include_in_schema=False)
async def connect(request: Request, user: OptionalUser, service: YouTubeService) -> RedirectResponse:
    if user is None:
        # A browser navigation: send them to sign in, then back to settings.
        return RedirectResponse(
            f"/api/auth/google/login?{urlencode({'next': '/settings'})}",
            status.HTTP_307_TEMPORARY_REDIRECT,
        )
    try:
        await service.ensure_eligible(user)
    except NoAnglerProfile as exc:
        return _error(exc.code)
    state, challenge = _connect_flow(request).begin()
    return RedirectResponse(
        service.authorization_url(state=state, code_challenge=challenge),
        status.HTTP_307_TEMPORARY_REDIRECT,
    )


@router.get("/callback", include_in_schema=False)
async def callback(
    request: Request,
    user: OptionalUser,
    service: YouTubeService,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    # Consume first: state/verifier are single-use whatever happens next.
    pending = _connect_flow(request).consume(state)
    if error:
        return _error(YouTubeErrorCode.cancelled)
    # Signed out mid-flow (or a forged/replayed callback): redirect, never a
    # JSON 401 on a browser navigation.
    if pending is None or not code or user is None:
        return _error(YouTubeErrorCode.invalid_request)

    try:
        await service.connect(user, code, pending.verifier)
    except YouTubeIntegrationError as exc:
        return _error(exc.code)
    except GoogleError:
        return _error(YouTubeErrorCode.failed)
    return _to_settings(youtube="connected")
