"""Google OAuth 2.0 / OpenID Connect client.

Plain ``httpx`` against the documented REST endpoints: the Google SDK is
synchronous and would block the event loop (see Docs/tech-stack.md). The
``httpx.AsyncClient`` is injected so tests can swap in a MockTransport.

One client serves every grant; a ``GrantSpec`` (see ``grants.py``) carries
what differs between them. Tokens are never logged — ``TokenSet`` hides them
from its repr.
"""

import base64
import hashlib
import json
import secrets
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Literal
from urllib.parse import urlencode

import httpx

from app.integrations.google.errors import GoogleAuthError, GoogleUnavailable, GrantRevoked

AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
GOOGLE_ISSUERS = frozenset({"accounts.google.com", "https://accounts.google.com"})


@dataclass(frozen=True)
class GrantSpec:
    """What one OAuth grant asks Google for."""

    scopes: tuple[str, ...]
    redirect_uri: str
    access_type: Literal["online", "offline"]
    prompt: str
    include_granted_scopes: bool = False


@dataclass(frozen=True)
class TokenSet:
    """A token-endpoint response. ``refresh_token`` is None on refreshes (Google
    keeps the existing one) and on online grants."""

    access_token: str = field(repr=False)
    expires_at: datetime
    scopes: frozenset[str]
    refresh_token: str | None = field(default=None, repr=False)
    id_token: str | None = field(default=None, repr=False)


@dataclass(frozen=True)
class GoogleIdentity:
    sub: str
    # None only when the caller allowed it (a Brand Account may have no email).
    email: str | None
    email_verified: bool
    name: str | None
    picture: str | None


def new_pkce_pair() -> tuple[str, str]:
    """Return ``(code_verifier, S256 code_challenge)``."""
    verifier = secrets.token_urlsafe(64)
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    challenge = base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")
    return verifier, challenge


def _decode_jwt_payload(token: str) -> dict:
    try:
        payload = token.split(".")[1]
        padded = payload + "=" * (-len(payload) % 4)
        claims = json.loads(base64.urlsafe_b64decode(padded))
    except (IndexError, ValueError) as exc:
        raise GoogleAuthError("Malformed id_token") from exc
    if not isinstance(claims, dict):
        raise GoogleAuthError("Malformed id_token")
    return claims


def _error_code(resp: httpx.Response) -> str | None:
    try:
        body = resp.json()
    except ValueError:
        return None
    return body.get("error") if isinstance(body, dict) else None


class GoogleOAuthClient:
    def __init__(
        self,
        http: httpx.AsyncClient,
        *,
        client_id: str,
        client_secret: str,
    ) -> None:
        self.http = http
        self.client_id = client_id
        self.client_secret = client_secret

    def authorize_url(self, grant: GrantSpec, *, state: str, code_challenge: str) -> str:
        """The consent URL to send the browser to."""
        params = {
            "client_id": self.client_id,
            "redirect_uri": grant.redirect_uri,
            "response_type": "code",
            "scope": " ".join(grant.scopes),
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "access_type": grant.access_type,
            "prompt": grant.prompt,
        }
        if grant.include_granted_scopes:
            params["include_granted_scopes"] = "true"
        return f"{AUTHORIZE_URL}?{urlencode(params)}"

    async def exchange_code(self, grant: GrantSpec, code: str, code_verifier: str) -> TokenSet:
        """Swap an authorization code for tokens. Raises ``GoogleAuthError`` if
        Google rejects it, ``GoogleUnavailable`` if Google can't be reached."""
        resp = await self._post_token(
            {
                "grant_type": "authorization_code",
                "code": code,
                "code_verifier": code_verifier,
                "redirect_uri": grant.redirect_uri,
            }
        )
        if resp.status_code != 200:
            raise GoogleAuthError(f"Token exchange failed ({resp.status_code})")
        return self._token_set(resp)

    async def refresh(self, refresh_token: str) -> TokenSet:
        """Mint a new access token. Raises ``GrantRevoked`` on ``invalid_grant``
        (the refresh token is dead), ``GoogleUnavailable`` on transient failure."""
        resp = await self._post_token(
            {"grant_type": "refresh_token", "refresh_token": refresh_token}
        )
        if resp.status_code != 200:
            if _error_code(resp) == "invalid_grant":
                raise GrantRevoked("Refresh token is no longer valid")
            raise GoogleAuthError(f"Token refresh failed ({resp.status_code})")
        return self._token_set(resp)

    async def revoke(self, token: str) -> bool:
        """Best-effort revoke of a token (and, for a refresh token, its access
        tokens). Never raises; returns whether Google confirmed it.

        Note Google revokes per Cloud project: this drops every scope the user
        granted Castline, sign-in's included. Our session doesn't depend on
        Google tokens, so the user stays signed in.
        """
        try:
            # Form body, never the query string — URLs end up in access logs.
            resp = await self.http.post(REVOKE_URL, data={"token": token})
        except httpx.HTTPError:
            return False
        return resp.status_code == 200

    def identity_from(self, tokens: TokenSet, *, require_email: bool) -> GoogleIdentity:
        """The account behind ``tokens``, from its id_token.

        No signature check: the token came straight from Google's token
        endpoint over TLS, which Google documents as sufficient for the
        authorization-code flow. aud/iss/exp are cheap defence in depth.
        """
        if tokens.id_token is None:
            raise GoogleAuthError("No id_token in token response")
        claims = _decode_jwt_payload(tokens.id_token)
        if claims.get("aud") != self.client_id:
            raise GoogleAuthError("id_token audience mismatch")
        if claims.get("iss") not in GOOGLE_ISSUERS:
            raise GoogleAuthError("id_token issuer mismatch")
        exp = claims.get("exp")
        if not isinstance(exp, (int, float)) or exp < time.time():
            raise GoogleAuthError("id_token expired")
        sub, email = claims.get("sub"), claims.get("email")
        if not isinstance(sub, str) or not sub:
            raise GoogleAuthError("id_token missing sub")
        if not isinstance(email, str) or not email:
            if require_email:
                raise GoogleAuthError("id_token missing email")
            email = None
        return GoogleIdentity(
            sub=sub,
            email=email,
            email_verified=claims.get("email_verified") is True,
            name=claims.get("name"),
            picture=claims.get("picture"),
        )

    async def _post_token(self, data: dict[str, str]) -> httpx.Response:
        try:
            resp = await self.http.post(
                TOKEN_URL,
                data={**data, "client_id": self.client_id, "client_secret": self.client_secret},
            )
        except httpx.HTTPError as exc:
            raise GoogleUnavailable("Token endpoint unreachable") from exc
        if resp.status_code >= 500:
            raise GoogleUnavailable(f"Token endpoint error ({resp.status_code})")
        return resp

    @staticmethod
    def _token_set(resp: httpx.Response) -> TokenSet:
        body = resp.json()
        access_token = body.get("access_token")
        if not isinstance(access_token, str) or not access_token:
            raise GoogleAuthError("No access_token in token response")
        expires_in = body.get("expires_in")
        if not isinstance(expires_in, int):
            expires_in = 3600
        return TokenSet(
            access_token=access_token,
            expires_at=datetime.now(UTC) + timedelta(seconds=expires_in),
            scopes=frozenset(str(body.get("scope", "")).split()),
            refresh_token=body.get("refresh_token") or None,
            id_token=body.get("id_token") or None,
        )
