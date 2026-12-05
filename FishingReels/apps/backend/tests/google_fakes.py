"""Fakes for Google's OAuth endpoints, faked at the httpx transport layer."""

import base64
import json
import time
from collections.abc import Callable

import httpx

from app.core.config import settings
from app.services.google_oauth import TOKEN_URL


def make_id_token(**overrides) -> str:
    """An unsigned JWT shaped like Google's id_token (we don't verify sigs)."""
    claims = {
        "iss": "https://accounts.google.com",
        "aud": settings.google_client_id,
        "sub": "google-sub-123",
        "email": "wade@example.com",
        "email_verified": True,
        "name": "Wade Fisher",
        "picture": "https://lh3.googleusercontent.com/a/wade",
        "exp": int(time.time()) + 3600,
    }
    claims.update(overrides)
    for key in [k for k, v in claims.items() if v is None]:
        del claims[key]

    def seg(obj: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(obj).encode()).rstrip(b"=").decode()

    return f"{seg({'alg': 'RS256'})}.{seg(claims)}.signature"


def token_endpoint(
    id_token: str | None = None,
    status_code: int = 200,
    requests: list[httpx.Request] | None = None,
) -> Callable[[httpx.Request], httpx.Response]:
    """MockTransport handler for Google's token endpoint. Appends each request
    to ``requests`` (if given) so tests can inspect the form body."""

    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == TOKEN_URL, f"unexpected call to {request.url}"
        if requests is not None:
            requests.append(request)
        if status_code != 200:
            return httpx.Response(status_code, json={"error": "invalid_grant"})
        return httpx.Response(
            200,
            json={
                "access_token": "ya29.fake",
                "expires_in": 3599,
                "token_type": "Bearer",
                "id_token": id_token or make_id_token(),
            },
        )

    return handler
