"""Google OAuth 2.0 / OpenID Connect client — the only code that talks to Google.

Plain ``httpx`` against the documented REST endpoints: the Google SDK is
synchronous and would block the event loop (see Docs/tech-stack.md). The
``httpx.AsyncClient`` is injected so tests can swap in a MockTransport.
"""

import base64
import hashlib
import json
import secrets
import time
from dataclasses import dataclass
from urllib.parse import urlencode

import httpx

AUTHORIZE_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_ISSUERS = frozenset({"accounts.google.com", "https://accounts.google.com"})
LOGIN_SCOPES = "openid email profile"


class GoogleAuthError(Exception):
    """The code exchange failed or Google's response didn't check out."""


@dataclass(frozen=True)
class GoogleIdentity:
    sub: str
    email: str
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


class GoogleOAuthClient:
    def __init__(
        self,
        http: httpx.AsyncClient,
        *,
        client_id: str,
        client_secret: str,
        redirect_uri: str,
    ) -> None:
        self.http = http
        self.client_id = client_id
        self.client_secret = client_secret
        self.redirect_uri = redirect_uri

    def login_url(self, *, state: str, code_challenge: str) -> str:
        """Consent URL for identity-only sign-in (non-sensitive scopes)."""
        params = {
            "client_id": self.client_id,
            "redirect_uri": self.redirect_uri,
            "response_type": "code",
            "scope": LOGIN_SCOPES,
            "state": state,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            # Identity needs no refresh token, so don't ask for one.
            "access_type": "online",
            "prompt": "select_account",
        }
        return f"{AUTHORIZE_URL}?{urlencode(params)}"

    async def exchange_code(self, code: str, code_verifier: str) -> GoogleIdentity:
        """Swap an authorization code for the signed-in user's identity."""
        try:
            resp = await self.http.post(
                TOKEN_URL,
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "code_verifier": code_verifier,
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "redirect_uri": self.redirect_uri,
                },
            )
        except httpx.HTTPError as exc:
            raise GoogleAuthError("Token endpoint unreachable") from exc
        if resp.status_code != 200:
            raise GoogleAuthError(f"Token exchange failed ({resp.status_code})")

        id_token = resp.json().get("id_token")
        if not isinstance(id_token, str):
            raise GoogleAuthError("No id_token in token response")
        return self._identity_from_id_token(id_token)

    def _identity_from_id_token(self, id_token: str) -> GoogleIdentity:
        # No signature check: the token came straight from Google's token
        # endpoint over TLS, which Google documents as sufficient for the
        # authorization-code flow. aud/iss/exp are cheap defence in depth.
        claims = _decode_jwt_payload(id_token)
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
            raise GoogleAuthError("id_token missing email")
        return GoogleIdentity(
            sub=sub,
            email=email,
            email_verified=claims.get("email_verified") is True,
            name=claims.get("name"),
            picture=claims.get("picture"),
        )
