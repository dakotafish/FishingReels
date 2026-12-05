"""GoogleOAuthClient — URL building and code exchange, Google faked via MockTransport."""

import base64
import hashlib
import time
from urllib.parse import parse_qs, urlsplit

import httpx
import pytest

from app.core.config import settings
from app.services.google_oauth import (
    AUTHORIZE_URL,
    GoogleAuthError,
    GoogleOAuthClient,
    new_pkce_pair,
)
from tests.google_fakes import make_id_token, token_endpoint


def _client(handler) -> GoogleOAuthClient:
    return GoogleOAuthClient(
        httpx.AsyncClient(transport=httpx.MockTransport(handler)),
        client_id=settings.google_client_id,
        client_secret=settings.google_client_secret,
        redirect_uri=settings.google_redirect_uri,
    )


def test_pkce_challenge_is_s256_of_verifier():
    verifier, challenge = new_pkce_pair()
    expected = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
    assert challenge == expected.rstrip(b"=").decode()
    assert 43 <= len(verifier) <= 128  # RFC 7636 bounds


def test_login_url_requests_identity_scopes_only():
    url = _client(token_endpoint()).login_url(state="st", code_challenge="ch")

    parts = urlsplit(url)
    assert f"{parts.scheme}://{parts.netloc}{parts.path}" == AUTHORIZE_URL
    q = {k: v[0] for k, v in parse_qs(parts.query).items()}
    assert q["scope"] == "openid email profile"
    assert q["access_type"] == "online"
    assert q["code_challenge_method"] == "S256"
    assert q["state"] == "st" and q["code_challenge"] == "ch"
    assert q["redirect_uri"] == settings.google_redirect_uri


async def test_exchange_code_posts_form_and_returns_identity():
    seen: list[httpx.Request] = []
    identity = await _client(token_endpoint(requests=seen)).exchange_code("the-code", "the-verifier")

    assert identity.sub == "google-sub-123"
    assert identity.email == "wade@example.com"
    assert identity.email_verified is True
    assert identity.name == "Wade Fisher"
    form = parse_qs(seen[0].content.decode())
    assert form["grant_type"] == ["authorization_code"]
    assert form["code"] == ["the-code"]
    assert form["code_verifier"] == ["the-verifier"]
    assert form["redirect_uri"] == [settings.google_redirect_uri]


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
async def test_exchange_code_rejects_bad_claims(overrides):
    client = _client(token_endpoint(id_token=make_id_token(**overrides)))
    with pytest.raises(GoogleAuthError):
        await client.exchange_code("c", "v")


async def test_exchange_code_rejects_garbage_id_token():
    with pytest.raises(GoogleAuthError):
        await _client(token_endpoint(id_token="not-a-jwt")).exchange_code("c", "v")


async def test_exchange_code_non_200_is_auth_error():
    with pytest.raises(GoogleAuthError):
        await _client(token_endpoint(status_code=400)).exchange_code("c", "v")


async def test_exchange_code_network_failure_is_auth_error():
    def boom(request):
        raise httpx.ConnectError("down", request=request)

    with pytest.raises(GoogleAuthError):
        await _client(boom).exchange_code("c", "v")


async def test_email_verified_missing_reads_false():
    client = _client(token_endpoint(id_token=make_id_token(email_verified=None)))
    assert (await client.exchange_code("c", "v")).email_verified is False
