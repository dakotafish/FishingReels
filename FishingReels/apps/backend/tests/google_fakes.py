"""A fake Google, faked at the httpx transport layer.

``FakeGoogle`` routes each request by URL to a fake endpoint — token (code
exchange and refresh, told apart by ``grant_type``), revoke, YouTube
channels.list and liveStreams.list — and records every request. Behaviour is
set through plain attributes before (or during) a test. Any other URL fails the
test loudly, so nothing can quietly reach the network.
"""

import base64
import json
import time
from typing import Literal
from urllib.parse import parse_qs

import httpx

from app.core.config import settings
from app.integrations.google.grants import YOUTUBE_SCOPE
from app.integrations.google.oauth import REVOKE_URL, TOKEN_URL
from app.integrations.google.youtube import CHANNELS_URL, LIVE_STREAMS_URL


def make_id_token(**overrides) -> str:
    """An unsigned JWT shaped like Google's id_token (we don't verify sigs).
    Overriding a claim with None removes it."""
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


def channel_item(channel_id: str = "UC-wade", title: str = "Wade Fishes") -> dict:
    """One channels.list ``items[]`` entry."""
    return {
        "id": channel_id,
        "snippet": {
            "title": title,
            "thumbnails": {"default": {"url": f"https://yt3.ggpht.com/{channel_id}"}},
        },
    }


def _api_error(status: int, reason: str) -> httpx.Response:
    return httpx.Response(
        status, json={"error": {"code": status, "errors": [{"reason": reason}]}}
    )


def form(request: httpx.Request) -> dict[str, str]:
    """A request's urlencoded body as a flat dict."""
    return {k: v[0] for k, v in parse_qs(request.content.decode()).items()}


class FakeGoogle:
    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        # Code exchange (grant_type=authorization_code).
        self.exchange_status = 200
        self.access_token = "ya29.fake-access"
        self.refresh_token: str | None = "1//fake-refresh"
        self.scope = f"openid email {YOUTUBE_SCOPE}"
        self.id_token: str | None = make_id_token()
        # Refresh (grant_type=refresh_token).
        self.refresh_status = 200
        self.refresh_error = "invalid_grant"
        self.refreshed_access_token = "ya29.refreshed"
        # Revoke.
        self.revoke_status = 200
        # YouTube Data API.
        self.channels: list[dict] = [channel_item()]
        self.channels_status = 200
        self.live: Literal["enabled", "disabled", "unknown"] = "enabled"

    def calls(self, url: str) -> list[httpx.Request]:
        """Recorded requests to ``url`` (query string ignored)."""
        return [r for r in self.requests if str(r.url).split("?")[0] == url]

    def handler(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        url = str(request.url).split("?")[0]
        if url == TOKEN_URL:
            if form(request).get("grant_type") == "refresh_token":
                return self._refresh()
            return self._exchange()
        if url == REVOKE_URL:
            return httpx.Response(self.revoke_status)
        if url == CHANNELS_URL:
            if self.channels_status != 200:
                return _api_error(self.channels_status, "forbidden")
            return httpx.Response(200, json={"items": self.channels})
        if url == LIVE_STREAMS_URL:
            if self.live == "enabled":
                return httpx.Response(200, json={"items": []})
            if self.live == "disabled":
                return _api_error(403, "liveStreamingNotEnabled")
            return _api_error(400, "somethingElse")
        raise AssertionError(f"unexpected call to {request.url}")

    def _exchange(self) -> httpx.Response:
        if self.exchange_status != 200:
            return httpx.Response(self.exchange_status, json={"error": "invalid_grant"})
        body = {
            "access_token": self.access_token,
            "expires_in": 3599,
            "token_type": "Bearer",
            "scope": self.scope,
        }
        if self.refresh_token is not None:
            body["refresh_token"] = self.refresh_token
        if self.id_token is not None:
            body["id_token"] = self.id_token
        return httpx.Response(200, json=body)

    def _refresh(self) -> httpx.Response:
        if self.refresh_status != 200:
            return httpx.Response(self.refresh_status, json={"error": self.refresh_error})
        return httpx.Response(
            200,
            json={
                "access_token": self.refreshed_access_token,
                "expires_in": 3599,
                "token_type": "Bearer",
                "scope": self.scope,
            },
        )

    def http_client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(transport=httpx.MockTransport(self.handler))
