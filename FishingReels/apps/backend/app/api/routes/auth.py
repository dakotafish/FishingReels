"""Google sign-in (OAuth 2.0 authorization-code flow + PKCE) and the session.

``/google/login`` and ``/google/callback`` are browser navigations — a
full-page redirect chain, not JSON APIs — so they're kept out of the OpenAPI
schema (and therefore out of the generated frontend types). Failures in the
callback redirect home with ``?auth_error=`` rather than stranding the user on
a JSON error page mid-flow.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import RedirectResponse

from app.api.deps import CurrentUser, get_auth_service, get_google_oauth_client
from app.api.oauth_state import OAuthFlowState
from app.core.config import settings
from app.integrations.google.errors import GoogleError
from app.integrations.google.grants import login_grant
from app.integrations.google.oauth import GoogleOAuthClient
from app.schemas.auth import MeRead, UserRead
from app.services.auth_service import AuthService, safe_next_path

router = APIRouter(prefix="/auth", tags=["auth"])


def _login_flow(request: Request) -> OAuthFlowState:
    return OAuthFlowState(request.session, purpose="login")


def _auth_error(reason: str) -> RedirectResponse:
    return RedirectResponse(f"/?auth_error={reason}", status.HTTP_302_FOUND)


@router.get("/google/login", include_in_schema=False)
async def google_login(
    request: Request,
    google: Annotated[GoogleOAuthClient, Depends(get_google_oauth_client)],
    next: str | None = None,
) -> RedirectResponse:
    state, challenge = _login_flow(request).begin(next=safe_next_path(next))
    return RedirectResponse(
        google.authorize_url(
            login_grant(settings.google_redirect_uri), state=state, code_challenge=challenge
        ),
        status.HTTP_307_TEMPORARY_REDIRECT,
    )


@router.get("/google/callback", include_in_schema=False)
async def google_callback(
    request: Request,
    google: Annotated[GoogleOAuthClient, Depends(get_google_oauth_client)],
    auth: Annotated[AuthService, Depends(get_auth_service)],
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    # Consume first: the state/verifier are single-use whatever happens next.
    pending = _login_flow(request).consume(state)
    if error:
        return _auth_error("cancelled")
    if pending is None or not code:
        return _auth_error("invalid_request")

    grant = login_grant(settings.google_redirect_uri)
    try:
        tokens = await google.exchange_code(grant, code, pending.verifier)
        identity = google.identity_from(tokens, require_email=True)
    except GoogleError:
        return _auth_error("failed")

    user = await auth.sign_in(identity)
    # Fresh session on login (prevents session fixation).
    request.session.clear()
    request.session["user_id"] = str(user.id)
    return RedirectResponse(safe_next_path(pending.extra.get("next")), status.HTTP_302_FOUND)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(request: Request) -> Response:
    request.session.clear()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/me", response_model=MeRead)
async def me(
    user: CurrentUser,
    auth: Annotated[AuthService, Depends(get_auth_service)],
) -> MeRead:
    angler = await auth.get_angler(user)
    return MeRead(user=UserRead.model_validate(user), angler=angler)
