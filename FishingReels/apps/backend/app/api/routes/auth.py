"""Google sign-in (OAuth 2.0 authorization-code flow + PKCE) and the session.

``/google/login`` and ``/google/callback`` are browser navigations — a
full-page redirect chain, not JSON APIs — so they're kept out of the OpenAPI
schema (and therefore out of the generated frontend types). Failures in the
callback redirect home with ``?auth_error=`` rather than stranding the user on
a JSON error page mid-flow.
"""

import secrets
from typing import Annotated

from fastapi import APIRouter, Depends, Request, Response, status
from fastapi.responses import RedirectResponse

from app.api.deps import CurrentUser, get_auth_service, get_google_oauth_client
from app.schemas.auth import MeRead, UserRead
from app.services.auth_service import AuthService, safe_next_path
from app.services.google_oauth import GoogleAuthError, GoogleOAuthClient, new_pkce_pair

router = APIRouter(prefix="/auth", tags=["auth"])

# Session key for in-flight OAuth state. ``purpose`` lets a later flow (the
# YouTube connect grant) share the callback machinery without confusing grants.
_OAUTH_KEY = "oauth"


def _auth_error(reason: str) -> RedirectResponse:
    return RedirectResponse(f"/?auth_error={reason}", status.HTTP_302_FOUND)


@router.get("/google/login", include_in_schema=False)
async def google_login(
    request: Request,
    google: Annotated[GoogleOAuthClient, Depends(get_google_oauth_client)],
    next: str | None = None,
) -> RedirectResponse:
    state = secrets.token_urlsafe(32)
    verifier, challenge = new_pkce_pair()
    request.session[_OAUTH_KEY] = {
        "purpose": "login",
        "state": state,
        "verifier": verifier,
        "next": safe_next_path(next),
    }
    return RedirectResponse(
        google.login_url(state=state, code_challenge=challenge),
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
    # Pop first: the state/verifier are single-use whatever happens next.
    pending = request.session.pop(_OAUTH_KEY, None)
    if error:
        return _auth_error("cancelled")
    if (
        not isinstance(pending, dict)
        or pending.get("purpose") != "login"
        or not code
        or not state
        or not secrets.compare_digest(state, str(pending.get("state", "")))
    ):
        return _auth_error("invalid_request")

    try:
        identity = await google.exchange_code(code, pending["verifier"])
    except GoogleAuthError:
        return _auth_error("failed")

    user = await auth.sign_in(identity)
    # Fresh session on login (prevents session fixation).
    request.session.clear()
    request.session["user_id"] = str(user.id)
    return RedirectResponse(safe_next_path(pending.get("next")), status.HTTP_302_FOUND)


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
