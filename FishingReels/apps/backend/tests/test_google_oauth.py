"""GoogleOAuthClient — URL building, code exchange, refresh, revoke."""

import base64
import hashlib
import time
from datetime import UTC, datetime
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from app.core.config import settings
from app.integrations.google.errors import GoogleAuthError, GoogleUnavailable, GrantRevoked
from app.integrations.google.grants import YOUTUBE_SCOPE, login_grant, youtube_grant
from app.integrations.google.oauth import (
    AUTHORIZE_URL,
    REVOKE_URL,
    TOKEN_URL,
    GoogleOAuthClient,
    new_pkce_pair,
)
from tests.google_fakes import FakeGoogle, form, make_id_token

LOGIN = login_grant(settings.google_redirect_uri)
YOUTUBE = youtube_grant(settings.youtube_redirect_uri)


def _client(fake: FakeGoogle) -> GoogleOAuthClient:
    return GoogleOAuthClient(
        fake.http_client(),
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
    )


def _query(url: str) -> dict[str, str]:
    parts = urlsplit(url)
    assert f"{parts.scheme}://{parts.netloc}{parts.path}" == AUTHORIZE_URL
    return {k: v[0] for k, v in parse_qs(parts.query).items()}


def test_pkce_challenge_is_s256_of_verifier():
    verifier, challenge = new_pkce_pair()
    expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    assert challenge == expected.rstrip(b"=").decode()
    assert 43 <= len(verifier) <= 128  # RFC 7636 bounds


def test_login_url_requests_identity_scopes_only():
    q = _query(_client(FakeGoogle()).authorize_url(LOGIN, state="st", code_challenge="ch"))
    assert q["scope"] == "openid email profile"
    assert q["access_type"] == "online"
    assert q["prompt"] == "select_account"
    assert "include_granted_scopes" not in q
    assert q["code_challenge_method"] == "S256"
    assert q["state"] == "st" and q["code_challenge"] == "ch"
    assert q["redirect_uri"] == settings.google_redirect_uri


def test_youtube_url_requests_offline_consent():
    q = _query(_client(FakeGoogle()).authorize_url(YOUTUBE, state="st", code_challenge="ch"))
    assert q["scope"] == f"openid email {YOUTUBE_SCOPE}"
    assert q["access_type"] == "offline"
    assert q["prompt"] == "consent"
    assert q["include_granted_scopes"] == "true"
    assert q["redirect_uri"] == settings.youtube_redirect_uri


async def test_exchange_code_posts_form_and_returns_token_set():
    fake = FakeGoogle()
    tokens = await _client(fake).exchange_code(YOUTUBE, "the-code", "the-verifier")

    assert tokens.access_token == "ya29.fake-access"
    assert tokens.refresh_token == "1//fake-refresh"
    assert YOUTUBE_SCOPE in tokens.scopes
    assert tokens.expires_at > datetime.now(UTC)
    body = form(fake.calls(TOKEN_URL)[0])
    assert body["grant_type"] == "authorization_code"
    assert body["code"] == "the-code"
    assert body["code_verifier"] == "the-verifier"
    assert body["redirect_uri"] == settings.youtube_redirect_uri


async def test_token_set_repr_hides_tokens():
    tokens = await _client(FakeGoogle()).exchange_code(LOGIN, "c", "v")
    assert "ya29" not in repr(tokens) and "1//" not in repr(tokens)


async def test_identity_from_id_token():
    client = _client(FakeGoogle())
    identity = client.identity_from(await client.exchange_code(LOGIN, "c", "v"), require_email=True)
    assert identity.sub == "google-sub-123"
    assert identity.email == "wade@example.com"
    assert identity.email_verified is True
    assert identity.name == "Wade Fisher"


@pytest.mark.parametrize(
    "overrides",
    [
        {"aud": "someone-elses-client"},
        {"iss": "https://evil.example.com"},
        {"exp": int(time.time()) - 10},
        {"sub": None},
        {"email": None},
    ],
    ids=["aud", "iss", "exp", "no-sub", "no-email"],
)
async def test_identity_rejects_bad_claims(overrides):
    fake = FakeGoogle()
    fake.id_token = make_id_token(**overrides)
    client = _client(fake)
    tokens = await client.exchange_code(LOGIN, "c", "v")
    with pytest.raises(GoogleAuthError):
        client.identity_from(tokens, require_email=True)


async def test_identity_allows_missing_email_when_not_required():
    fake = FakeGoogle()
    fake.id_token = make_id_token(email=None)
    client = _client(fake)
    identity = client.identity_from(await client.exchange_code(YOUTUBE, "c", "v"), require_email=False)
    assert identity.email is None


async def test_identity_rejects_garbage_or_missing_id_token():
    fake = FakeGoogle()
    fake.id_token = "not-a-jwt"
    client = _client(fake)
    with pytest.raises(GoogleAuthError):
        client.identity_from(await client.exchange_code(LOGIN, "c", "v"), require_email=True)
    fake.id_token = None
    with pytest.raises(GoogleAuthError):
        client.identity_from(await client.exchange_code(LOGIN, "c", "v"), require_email=True)


async def test_email_verified_missing_reads_false():
    fake = FakeGoogle()
    fake.id_token = make_id_token(email_verified=None)
    client = _client(fake)
    identity = client.identity_from(await client.exchange_code(LOGIN, "c", "v"), require_email=True)
    assert identity.email_verified is False


async def test_exchange_code_rejected_is_auth_error():
    fake = FakeGoogle()
    fake.exchange_status = 400
    with pytest.raises(GoogleAuthError):
        await _client(fake).exchange_code(LOGIN, "c", "v")


async def test_exchange_code_network_failure_is_unavailable():
    def boom(request):
        raise httpx.ConnectError("down", request=request)

    client = GoogleOAuthClient(
        httpx.AsyncClient(transport=httpx.MockTransport(boom)),
        client_id="id",
        client_secret="secret",
    )
    with pytest.raises(GoogleUnavailable):
        await client.exchange_code(LOGIN, "c", "v")


async def test_refresh_returns_new_access_token():
    fake = FakeGoogle()
    tokens = await _client(fake).refresh("1//old-refresh")

    assert tokens.access_token == "ya29.refreshed"
    assert tokens.refresh_token is None  # Google keeps the existing one
    body = form(fake.calls(TOKEN_URL)[0])
    assert body["grant_type"] == "refresh_token"
    assert body["refresh_token"] == "1//old-refresh"


async def test_refresh_invalid_grant_is_grant_revoked():
    fake = FakeGoogle()
    fake.refresh_status = 400
    with pytest.raises(GrantRevoked):
        await _client(fake).refresh("1//dead")


async def test_refresh_other_400_is_auth_error_and_5xx_unavailable():
    fake = FakeGoogle()
    fake.refresh_status, fake.refresh_error = 400, "invalid_client"
    with pytest.raises(GoogleAuthError):
        await _client(fake).refresh("1//x")
    fake.refresh_status = 503
    with pytest.raises(GoogleUnavailable):
        await _client(fake).refresh("1//x")


async def test_revoke_sends_token_in_form_body_not_query():
    fake = FakeGoogle()
    assert await _client(fake).revoke("1//secret-refresh") is True

    (request,) = fake.calls(REVOKE_URL)
    assert form(request) == {"token": "1//secret-refresh"}
    assert "secret" not in str(request.url)


async def test_revoke_failure_never_raises():
    fake = FakeGoogle()
    fake.revoke_status = 400
    assert await _client(fake).revoke("t") is False

    def boom(request):
        raise httpx.ConnectError("down", request=request)

    client = GoogleOAuthClient(
        httpx.AsyncClient(transport=httpx.MockTransport(boom)),
        client_id="id",
        client_secret="secret",
    )
    assert await client.revoke("t") is False
