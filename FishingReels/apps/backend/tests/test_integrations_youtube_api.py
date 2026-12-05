"""/api/integrations/youtube/* — the browser flow and JSON API, Google faked."""

from datetime import UTC, datetime, timedelta
from urllib.parse import parse_qs, urlsplit

from app.core.config import settings
from app.integrations.google.grants import YOUTUBE_SCOPE
from app.integrations.google.oauth import REVOKE_URL
from app.repositories.google_account import GoogleAccountLinkRepository
from tests.conftest import sign_in

BASE = "/api/integrations/youtube"


async def _start_connect(client) -> str:
    """Hit /connect and return the state Google would echo back."""
    resp = await client.get(f"{BASE}/connect")
    assert resp.status_code == 307
    return parse_qs(urlsplit(resp.headers["location"]).query)["state"][0]


async def _connect(client) -> None:
    state = await _start_connect(client)
    resp = await client.get(f"{BASE}/callback", params={"code": "c", "state": state})
    assert resp.headers["location"] == "/settings?youtube=connected"


async def test_connect_redirects_to_google_for_offline_youtube_grant(
    anon_client, fake_google, make_angler_user
):
    sign_in(anon_client, await make_angler_user())

    resp = await anon_client.get(f"{BASE}/connect")

    assert resp.status_code == 307
    location = urlsplit(resp.headers["location"])
    assert location.netloc == "accounts.google.com"
    q = {k: v[0] for k, v in parse_qs(location.query).items()}
    assert YOUTUBE_SCOPE in q["scope"].split()
    assert q["access_type"] == "offline"
    assert q["prompt"] == "consent"
    assert q["redirect_uri"] == settings.youtube_redirect_uri


async def test_connect_anonymous_goes_to_sign_in(anon_client):
    resp = await anon_client.get(f"{BASE}/connect")
    assert resp.status_code == 307
    assert resp.headers["location"] == "/api/auth/google/login?next=%2Fsettings"


async def test_connect_without_angler_profile(anon_client, make_user):
    sign_in(anon_client, await make_user())
    resp = await anon_client.get(f"{BASE}/connect")
    assert resp.headers["location"] == "/settings?youtube_error=no_angler"


async def test_full_connect_flow_keeps_user_signed_in(anon_client, fake_google, make_angler_user):
    user = await make_angler_user()
    sign_in(anon_client, user)

    await _connect(anon_client)

    # Session not cleared: still the same signed-in user.
    me = await anon_client.get("/api/auth/me")
    assert me.status_code == 200 and me.json()["user"]["id"] == str(user.id)
    body = (await anon_client.get(BASE)).json()
    assert body["status"] == "connected"
    assert body["google_email"] == "wade@example.com"
    assert body["channel"]["youtube_channel_id"] == "UC-wade"
    assert body["channel"]["live_enabled"] is True


async def test_status_never_contains_tokens(anon_client, fake_google, make_angler_user):
    sign_in(anon_client, await make_angler_user())
    await _connect(anon_client)

    text = (await anon_client.get(BASE)).text
    assert "token" not in text and "ya29" not in text and "1//" not in text


async def test_status_not_connected(anon_client, make_angler_user):
    sign_in(anon_client, await make_angler_user())
    body = (await anon_client.get(BASE)).json()
    assert body == {"status": "not_connected", "google_email": None, "channel": None}


async def test_status_requires_sign_in(anon_client):
    assert (await anon_client.get(BASE)).status_code == 401


async def test_callback_cancelled(anon_client, fake_google, make_angler_user):
    sign_in(anon_client, await make_angler_user())
    await _start_connect(anon_client)
    resp = await anon_client.get(f"{BASE}/callback", params={"error": "access_denied"})
    assert resp.headers["location"] == "/settings?youtube_error=cancelled"


async def test_callback_state_mismatch_and_replay(anon_client, fake_google, make_angler_user):
    sign_in(anon_client, await make_angler_user())
    state = await _start_connect(anon_client)

    forged = await anon_client.get(f"{BASE}/callback", params={"code": "c", "state": "forged"})
    replay = await anon_client.get(f"{BASE}/callback", params={"code": "c", "state": state})

    assert forged.headers["location"] == "/settings?youtube_error=invalid_request"
    assert replay.headers["location"] == "/settings?youtube_error=invalid_request"


async def test_login_state_cannot_complete_a_youtube_callback(
    anon_client, fake_google, make_angler_user
):
    sign_in(anon_client, await make_angler_user())
    login = await anon_client.get("/api/auth/google/login")
    login_state = parse_qs(urlsplit(login.headers["location"]).query)["state"][0]

    resp = await anon_client.get(f"{BASE}/callback", params={"code": "c", "state": login_state})
    assert resp.headers["location"] == "/settings?youtube_error=invalid_request"


async def test_callback_when_user_gone_mid_flow(
    anon_client, fake_google, make_angler_user, db_session
):
    # The pending flow is intact but the session no longer names a user.
    user = await make_angler_user()
    sign_in(anon_client, user)
    state = await _start_connect(anon_client)
    await db_session.delete(user)
    await db_session.flush()

    resp = await anon_client.get(f"{BASE}/callback", params={"code": "c", "state": state})
    assert resp.headers["location"] == "/settings?youtube_error=invalid_request"


async def test_callback_reports_service_error_codes(anon_client, fake_google, make_angler_user):
    sign_in(anon_client, await make_angler_user())
    fake_google.channels = []
    state = await _start_connect(anon_client)

    resp = await anon_client.get(f"{BASE}/callback", params={"code": "c", "state": state})
    assert resp.headers["location"] == "/settings?youtube_error=no_channel"


async def test_callback_google_failure(anon_client, fake_google, make_angler_user):
    sign_in(anon_client, await make_angler_user())
    fake_google.exchange_status = 400
    state = await _start_connect(anon_client)

    resp = await anon_client.get(f"{BASE}/callback", params={"code": "c", "state": state})
    assert resp.headers["location"] == "/settings?youtube_error=failed"


async def test_disconnect(anon_client, fake_google, make_angler_user):
    sign_in(anon_client, await make_angler_user())
    await _connect(anon_client)

    resp = await anon_client.delete(BASE)

    assert resp.status_code == 204
    assert len(fake_google.calls(REVOKE_URL)) == 1
    assert (await anon_client.get(BASE)).json()["status"] == "revoked"
    assert (await anon_client.delete(BASE)).status_code == 204  # idempotent


async def test_live_check(anon_client, fake_google, make_angler_user):
    sign_in(anon_client, await make_angler_user())
    await _connect(anon_client)
    fake_google.live = "disabled"

    resp = await anon_client.post(f"{BASE}/live-check")

    assert resp.status_code == 200
    assert resp.json()["channel"]["live_enabled"] is False


async def test_live_check_not_connected_409(anon_client, fake_google, make_angler_user):
    sign_in(anon_client, await make_angler_user())
    resp = await anon_client.post(f"{BASE}/live-check")
    assert resp.status_code == 409
    assert resp.json() == {"detail": "not_connected"}


async def test_live_check_google_failure_503(anon_client, fake_google, make_angler_user, db_session):
    user = await make_angler_user()
    sign_in(anon_client, user)
    await _connect(anon_client)
    link = await GoogleAccountLinkRepository(db_session).get_for_user(user.id)
    link.access_token_expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await db_session.commit()
    fake_google.refresh_status, fake_google.refresh_error = 401, "invalid_client"

    resp = await anon_client.post(f"{BASE}/live-check")
    assert resp.status_code == 503
    assert (await anon_client.get(BASE)).json()["status"] == "connected"


async def test_live_check_after_google_revoked_the_grant(
    anon_client, fake_google, make_angler_user, db_session
):
    user = await make_angler_user()
    sign_in(anon_client, user)
    await _connect(anon_client)
    link = await GoogleAccountLinkRepository(db_session).get_for_user(user.id)
    link.access_token_expires_at = datetime.now(UTC) - timedelta(seconds=1)
    await db_session.commit()
    fake_google.refresh_status = 400  # invalid_grant

    assert (await anon_client.post(f"{BASE}/live-check")).status_code == 409
    assert (await anon_client.get(BASE)).json()["status"] == "revoked"
