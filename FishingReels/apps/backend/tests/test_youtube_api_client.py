"""YouTubeApiClient — channels.list and the live-enabled probe."""

import httpx
import pytest

from app.integrations.google.errors import GoogleApiError, GoogleUnavailable
from app.integrations.google.youtube import CHANNELS_URL, LIVE_STREAMS_URL, YouTubeApiClient
from tests.google_fakes import FakeGoogle, channel_item


def _client(fake: FakeGoogle) -> YouTubeApiClient:
    return YouTubeApiClient(fake.http_client())


async def test_my_channels_parses_items_and_sends_bearer():
    fake = FakeGoogle()
    channels = await _client(fake).my_channels("ya29.tok")

    assert [(c.channel_id, c.title) for c in channels] == [("UC-wade", "Wade Fishes")]
    assert channels[0].thumbnail_url == "https://yt3.ggpht.com/UC-wade"
    (request,) = fake.calls(CHANNELS_URL)
    assert request.headers["Authorization"] == "Bearer ya29.tok"
    assert request.url.params["mine"] == "true"


async def test_my_channels_empty_when_account_has_no_channel():
    fake = FakeGoogle()
    fake.channels = []
    assert await _client(fake).my_channels("t") == []


async def test_my_channels_thumbnail_falls_back_to_medium_then_none():
    fake = FakeGoogle()
    medium = channel_item("UC-a")
    medium["snippet"]["thumbnails"] = {"medium": {"url": "https://m"}}
    bare = channel_item("UC-b")
    bare["snippet"]["thumbnails"] = {}
    fake.channels = [medium, bare]
    channels = await _client(fake).my_channels("t")
    assert [c.thumbnail_url for c in channels] == ["https://m", None]


async def test_my_channels_error_raises_api_error():
    fake = FakeGoogle()
    fake.channels_status = 403
    with pytest.raises(GoogleApiError) as exc:
        await _client(fake).my_channels("t")
    assert exc.value.status == 403


async def test_my_channels_network_failure_unavailable():
    def boom(request):
        raise httpx.ConnectError("down", request=request)

    client = YouTubeApiClient(httpx.AsyncClient(transport=httpx.MockTransport(boom)))
    with pytest.raises(GoogleUnavailable):
        await client.my_channels("t")


@pytest.mark.parametrize(
    ("live", "expected"),
    [("enabled", True), ("disabled", False), ("unknown", None)],
)
async def test_live_enabled_probe(live, expected):
    fake = FakeGoogle()
    fake.live = live
    assert await _client(fake).live_enabled("t") is expected
    (request,) = fake.calls(LIVE_STREAMS_URL)
    assert request.url.params["maxResults"] == "1"


@pytest.mark.parametrize(
    "reason", ["liveStreamingNotEnabled", "insufficientLivePermissions", "insufficientPermissions"]
)
async def test_live_enabled_recognises_every_disabled_reason(reason):
    def handler(request):
        return httpx.Response(403, json={"error": {"errors": [{"reason": reason}]}})

    client = YouTubeApiClient(httpx.AsyncClient(transport=httpx.MockTransport(handler)))
    assert await client.live_enabled("t") is False


async def test_live_enabled_other_403_and_outage_are_unknown():
    def forbidden(request):
        return httpx.Response(403, json={"error": {"errors": [{"reason": "quotaExceeded"}]}})

    def down(request):
        raise httpx.ConnectError("down", request=request)

    for handler in (forbidden, down):
        client = YouTubeApiClient(httpx.AsyncClient(transport=httpx.MockTransport(handler)))
        assert await client.live_enabled("t") is None
