"""YouTube Data API v3 client — the calls phase 2 needs.

Authorized per call with a bearer access token (see ``GoogleTokenProvider``);
the ``httpx.AsyncClient`` is shared and injected.
"""

from dataclasses import dataclass

import httpx

from app.integrations.google.errors import GoogleApiError, GoogleUnavailable

API_BASE = "https://www.googleapis.com/youtube/v3"
CHANNELS_URL = f"{API_BASE}/channels"
LIVE_STREAMS_URL = f"{API_BASE}/liveStreams"

# 403 reasons meaning "this channel can't live stream (yet)". Google's docs name
# it inconsistently across pages, so accept all three.
_LIVE_DISABLED_REASONS = frozenset(
    {"liveStreamingNotEnabled", "insufficientLivePermissions", "insufficientPermissions"}
)


@dataclass(frozen=True)
class YouTubeChannelInfo:
    channel_id: str
    title: str
    thumbnail_url: str | None


def _reasons(resp: httpx.Response) -> list[str]:
    """The ``error.errors[].reason`` values of a Data API error, in order."""
    try:
        errors = resp.json()["error"]["errors"]
        return [e["reason"] for e in errors if isinstance(e, dict) and "reason" in e]
    except (ValueError, KeyError, TypeError):
        return []


class YouTubeApiClient:
    def __init__(self, http: httpx.AsyncClient) -> None:
        self.http = http

    async def my_channels(self, access_token: str) -> list[YouTubeChannelInfo]:
        """The channel(s) the token's account owns. A grant covers exactly one
        channel, so expect 0 (no channel yet) or 1."""
        resp = await self._get(
            CHANNELS_URL, access_token, {"part": "id,snippet", "mine": "true"}
        )
        if resp.status_code != 200:
            reasons = _reasons(resp)
            raise GoogleApiError(resp.status_code, reasons[0] if reasons else None)
        channels = []
        for item in resp.json().get("items", []):
            snippet = item.get("snippet", {})
            thumbs = snippet.get("thumbnails", {})
            thumb = (thumbs.get("default") or thumbs.get("medium") or {}).get("url")
            channels.append(
                YouTubeChannelInfo(
                    channel_id=item["id"],
                    title=snippet.get("title") or item["id"],
                    thumbnail_url=thumb,
                )
            )
        return channels

    async def live_enabled(self, access_token: str) -> bool | None:
        """Whether the channel can live stream: True, False, or None (unknown).

        Probes ``liveStreams.list`` (1 quota unit, creates nothing). A 200 means
        enabled *as far as we can tell* — only a real insert is definitive, so
        phase 3 must still handle the same 403s at go-live. Never raises:
        "unknown" is a valid answer.
        """
        try:
            resp = await self._get(
                LIVE_STREAMS_URL,
                access_token,
                {"part": "id", "mine": "true", "maxResults": "1"},
            )
        except GoogleUnavailable:
            return None
        if resp.status_code == 200:
            return True
        if resp.status_code == 403 and _LIVE_DISABLED_REASONS.intersection(_reasons(resp)):
            return False
        return None

    async def _get(self, url: str, access_token: str, params: dict[str, str]) -> httpx.Response:
        try:
            resp = await self.http.get(
                url, params=params, headers={"Authorization": f"Bearer {access_token}"}
            )
        except httpx.HTTPError as exc:
            raise GoogleUnavailable("YouTube API unreachable") from exc
        if resp.status_code >= 500:
            raise GoogleUnavailable(f"YouTube API error ({resp.status_code})")
        return resp
