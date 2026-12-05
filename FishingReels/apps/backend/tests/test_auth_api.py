"""/api/auth/* — the full browser flow with Google faked at the httpx layer."""

from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from app.api.deps import get_http_client
from app.core.config import SESSION_COOKIE_NAME
from app.main import app
from tests.conftest import session_cookie, sign_in
from tests.google_fakes import make_id_token, token_endpoint


@pytest.fixture
def fake_google():
    """Route outbound HTTP to a MockTransport handler set by the test."""
    state = {"handler": token_endpoint()}

    async def _client():
        transport = httpx.MockTransport(lambda req: state["handler"](req))
        async with httpx.AsyncClient(transport=transport) as client:
            yield client

    app.dependency_overrides[get_http_client] = _client
    yield state
    app.dependency_overrides.pop(get_http_client, None)


async def _start_login(client, next_path: str | None = None) -> str:
    """Hit /login and return the state Google would echo back."""
    params = {"next": next_path} if next_path else {}
    resp = await client.get("/api/auth/google/login", params=params)
    assert resp.status_code == 307
    query = parse_qs(urlsplit(resp.headers["location"]).query)
    return query["state"][0]


async def test_login_redirects_to_google_with_pkce(anon_client, fake_google):
    resp = await anon_client.get("/api/auth/google/login")

    assert resp.status_code == 307
    location = urlsplit(resp.headers["location"])
    assert location.netloc == "accounts.google.com"
    query = parse_qs(location.query)
    assert query["code_challenge_method"] == ["S256"]
    assert query["state"][0]
    assert SESSION_COOKIE_NAME in resp.cookies


async def test_full_sign_in_flow(anon_client, fake_google):
    seen: list[httpx.Request] = []
    fake_google["handler"] = token_endpoint(requests=seen)
    state = await _start_login(anon_client, "/anglers")

    resp = await anon_client.get(
        "/api/auth/google/callback", params={"code": "auth-code", "state": state}
    )

    assert resp.status_code == 302
    assert resp.headers["location"] == "/anglers"
    assert parse_qs(seen[0].content.decode())["code"] == ["auth-code"]

    me = await anon_client.get("/api/auth/me")
    assert me.status_code == 200
    body = me.json()
    assert body["user"]["email"] == "wade@example.com"
    assert body["user"]["user_type"] == "angler"
    assert "google_sub" not in body["user"]
    assert body["angler"]["slug"] == "wade-fisher"


async def test_open_redirect_next_is_neutralized(anon_client, fake_google):
    state = await _start_login(anon_client, "//evil.com/phish")

    resp = await anon_client.get(
        "/api/auth/google/callback", params={"code": "c", "state": state}
    )
    assert resp.headers["location"] == "/"


async def test_callback_state_mismatch_rejected(anon_client, fake_google):
    await _start_login(anon_client)

    resp = await anon_client.get(
        "/api/auth/google/callback", params={"code": "c", "state": "forged"}
    )

    assert resp.status_code == 302
    assert resp.headers["location"] == "/?auth_error=invalid_request"
    assert (await anon_client.get("/api/auth/me")).status_code == 401


async def test_callback_without_login_rejected(anon_client, fake_google):
    resp = await anon_client.get(
        "/api/auth/google/callback", params={"code": "c", "state": "s"}
    )
    assert resp.headers["location"] == "/?auth_error=invalid_request"


async def test_callback_missing_code_rejected(anon_client, fake_google):
    state = await _start_login(anon_client)
    resp = await anon_client.get("/api/auth/google/callback", params={"state": state})
    assert resp.headers["location"] == "/?auth_error=invalid_request"


async def test_state_is_single_use(anon_client, fake_google):
    state = await _start_login(anon_client)
    await anon_client.get("/api/auth/google/callback", params={"code": "c", "state": state})
    await anon_client.post("/api/auth/logout")

    replay = await anon_client.get(
        "/api/auth/google/callback", params={"code": "c", "state": state}
    )
    assert replay.headers["location"] == "/?auth_error=invalid_request"


async def test_user_cancel_redirects_home(anon_client, fake_google):
    await _start_login(anon_client)
    resp = await anon_client.get(
        "/api/auth/google/callback", params={"error": "access_denied"}
    )
    assert resp.headers["location"] == "/?auth_error=cancelled"


async def test_google_rejects_code(anon_client, fake_google):
    fake_google["handler"] = token_endpoint(status_code=400)
    state = await _start_login(anon_client)

    resp = await anon_client.get(
        "/api/auth/google/callback", params={"code": "garbage", "state": state}
    )
    assert resp.headers["location"] == "/?auth_error=failed"
    assert (await anon_client.get("/api/auth/me")).status_code == 401


async def test_wrong_audience_rejected(anon_client, fake_google):
    fake_google["handler"] = token_endpoint(id_token=make_id_token(aud="other-app"))
    state = await _start_login(anon_client)

    resp = await anon_client.get(
        "/api/auth/google/callback", params={"code": "c", "state": state}
    )
    assert resp.headers["location"] == "/?auth_error=failed"


async def test_me_anonymous_401(anon_client):
    assert (await anon_client.get("/api/auth/me")).status_code == 401


async def test_me_with_tampered_cookie_401(anon_client, make_user):
    user = await make_user()
    sign_in(anon_client, user)
    anon_client.cookies.set(SESSION_COOKIE_NAME, anon_client.cookies[SESSION_COOKIE_NAME][:-2] + "xx")
    assert (await anon_client.get("/api/auth/me")).status_code == 401


async def test_me_for_deleted_user_401(anon_client):
    anon_client.cookies.set(
        SESSION_COOKIE_NAME, session_cookie({"user_id": "00000000-0000-0000-0000-000000000000"})
    )
    assert (await anon_client.get("/api/auth/me")).status_code == 401


async def test_me_without_angler(anon_client, make_user):
    sign_in(anon_client, await make_user())
    resp = await anon_client.get("/api/auth/me")
    assert resp.status_code == 200
    assert resp.json()["angler"] is None


async def test_logout(anon_client, fake_google):
    state = await _start_login(anon_client)
    await anon_client.get("/api/auth/google/callback", params={"code": "c", "state": state})
    assert (await anon_client.get("/api/auth/me")).status_code == 200

    resp = await anon_client.post("/api/auth/logout")

    assert resp.status_code == 204
    assert (await anon_client.get("/api/auth/me")).status_code == 401
