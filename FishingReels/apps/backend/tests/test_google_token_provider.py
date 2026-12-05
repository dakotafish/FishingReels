"""GoogleTokenProvider — lazy refresh, invalid_grant and undecryptable tokens."""

from datetime import UTC, datetime, timedelta

import pytest
from cryptography.fernet import Fernet

from app.api.deps import get_token_cipher
from app.core.crypto import TokenCipher
from app.integrations.google.errors import GoogleAuthError, GoogleUnavailable
from app.integrations.google.oauth import TOKEN_URL
from app.models.enums import GoogleAccountStatus
from app.models.google_account import GoogleAccountLink
from app.repositories.google_account import GoogleAccountLinkRepository
from app.services.youtube_errors import NotConnected
from tests.google_fakes import FakeGoogle
from tests.youtube_helpers import build_service, build_token_provider


@pytest.fixture
def fake():
    return FakeGoogle()


@pytest.fixture
async def connected_user(db_session, fake, make_angler_user):
    user = await make_angler_user()
    await build_service(db_session, fake).connect(user, "code", "verifier")
    fake.requests.clear()
    return user


async def _link(db_session, user) -> GoogleAccountLink:
    link = await GoogleAccountLinkRepository(db_session).get_for_user(user.id)
    assert link is not None
    return link


async def _expire_access_token(db_session, user, *, in_seconds: int = -1) -> None:
    link = await _link(db_session, user)
    link.access_token_expires_at = datetime.now(UTC) + timedelta(seconds=in_seconds)
    await db_session.commit()


async def test_fresh_token_returned_without_calling_google(db_session, fake, connected_user):
    provider = build_token_provider(db_session, fake)
    token = await provider.get_valid_access_token(await _link(db_session, connected_user))
    assert token == "ya29.fake-access"
    assert fake.requests == []


@pytest.mark.parametrize("in_seconds", [-1, 30], ids=["expired", "within-skew"])
async def test_expiring_token_is_refreshed_and_stored(db_session, fake, connected_user, in_seconds):
    await _expire_access_token(db_session, connected_user, in_seconds=in_seconds)
    provider = build_token_provider(db_session, fake)

    token = await provider.get_valid_access_token(await _link(db_session, connected_user))

    assert token == "ya29.refreshed"
    assert len(fake.calls(TOKEN_URL)) == 1
    link = await _link(db_session, connected_user)
    assert get_token_cipher().decrypt(link.access_token_encrypted) == "ya29.refreshed"
    assert link.access_token_expires_at > datetime.now(UTC) + timedelta(minutes=30)
    # Google didn't rotate the refresh token, so the old one is kept.
    assert get_token_cipher().decrypt(link.refresh_token_encrypted) == "1//fake-refresh"


async def test_invalid_grant_marks_revoked_and_survives_rollback(db_session, fake, connected_user):
    await _expire_access_token(db_session, connected_user)
    fake.refresh_status = 400  # invalid_grant
    provider = build_token_provider(db_session, fake)

    with pytest.raises(NotConnected):
        await provider.get_valid_access_token(await _link(db_session, connected_user))

    # The revocation was committed before raising, so a caller's rollback
    # can't undo it.
    await db_session.rollback()
    link = await _link(db_session, connected_user)
    assert link.status == GoogleAccountStatus.revoked
    assert link.refresh_token_encrypted is None
    assert link.channel.active is False


@pytest.mark.parametrize(
    ("status", "error"),
    [(503, GoogleUnavailable), (401, GoogleAuthError)],
    ids=["outage", "rejected-client"],
)
async def test_other_refresh_failures_leave_link_untouched(
    db_session, fake, connected_user, status, error
):
    await _expire_access_token(db_session, connected_user)
    fake.refresh_status, fake.refresh_error = status, "invalid_client"

    with pytest.raises(error):
        await build_token_provider(db_session, fake).get_valid_access_token(
            await _link(db_session, connected_user)
        )

    link = await _link(db_session, connected_user)
    assert link.status == GoogleAccountStatus.active
    assert link.refresh_token_encrypted is not None


async def test_undecryptable_tokens_mark_revoked(db_session, fake, connected_user):
    # The key that encrypted them was dropped from TOKEN_ENCRYPTION_KEY.
    provider = build_token_provider(db_session, fake)
    provider.cipher = TokenCipher([Fernet.generate_key().decode()])

    with pytest.raises(NotConnected):
        await provider.get_valid_access_token(await _link(db_session, connected_user))

    await db_session.rollback()
    assert (await _link(db_session, connected_user)).status == GoogleAccountStatus.revoked


async def test_revoked_link_raises(db_session, fake, connected_user):
    await build_service(db_session, fake).disconnect(connected_user)
    with pytest.raises(NotConnected):
        await build_token_provider(db_session, fake).get_valid_access_token(
            await _link(db_session, connected_user)
        )
