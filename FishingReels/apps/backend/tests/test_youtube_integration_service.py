"""YouTubeIntegrationService — connect / disconnect / live check, Google faked."""

import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.api.deps import get_token_cipher
from app.integrations.google.errors import GoogleAuthError
from app.integrations.google.grants import YOUTUBE_SCOPE
from app.integrations.google.oauth import REVOKE_URL
from app.models.enums import GoogleAccountStatus
from app.models.google_account import GoogleAccountLink
from app.services.youtube_errors import (
    ConnectRejected,
    NoAnglerProfile,
    NotConnected,
    YouTubeErrorCode,
)
from tests.google_fakes import FakeGoogle, channel_item, form, make_id_token
from tests.youtube_helpers import build_service


@pytest.fixture
def fake():
    return FakeGoogle()


@pytest.fixture
def service(db_session, fake):
    return build_service(db_session, fake)


async def _links(db_session) -> list[GoogleAccountLink]:
    return list((await db_session.scalars(select(GoogleAccountLink))).all())


async def test_connect_stores_encrypted_tokens_and_channel(service, make_angler_user):
    user = await make_angler_user()

    link = await service.connect(user, "code", "verifier")

    assert link.status == GoogleAccountStatus.active
    assert link.google_sub == "google-sub-123"
    assert link.google_email == "wade@example.com"
    assert YOUTUBE_SCOPE in link.scopes.split()
    # Ciphertext at rest, decrypting back to the real tokens.
    assert "ya29" not in link.access_token_encrypted
    assert "1//" not in link.refresh_token_encrypted
    cipher = get_token_cipher()
    assert cipher.decrypt(link.access_token_encrypted) == "ya29.fake-access"
    assert cipher.decrypt(link.refresh_token_encrypted) == "1//fake-refresh"
    assert link.channel.youtube_channel_id == "UC-wade"
    assert link.channel.title == "Wade Fishes"
    assert link.channel.active is True
    assert link.channel.live_enabled is True
    assert link.channel.live_checked_at is not None


async def test_connect_requires_angler_profile(service, make_user):
    with pytest.raises(NoAnglerProfile):
        await service.connect(await make_user(), "code", "verifier")


@pytest.mark.parametrize(
    ("setup", "code"),
    [
        (lambda f: setattr(f, "refresh_token", None), YouTubeErrorCode.no_refresh_token),
        (lambda f: setattr(f, "scope", "openid email"), YouTubeErrorCode.missing_scope),
        (lambda f: setattr(f, "channels", []), YouTubeErrorCode.no_channel),
    ],
    ids=["no-refresh-token", "missing-scope", "no-channel"],
)
async def test_connect_rejects_unusable_grants(service, fake, make_angler_user, db_session, setup, code):
    setup(fake)
    with pytest.raises(ConnectRejected) as exc:
        await service.connect(await make_angler_user(), "code", "verifier")
    assert exc.value.code == code
    assert await _links(db_session) == []


async def test_connect_google_rejects_code(service, fake, make_angler_user):
    fake.exchange_status = 400
    with pytest.raises(GoogleAuthError):
        await service.connect(await make_angler_user(), "code", "verifier")


async def test_brand_account_without_email_is_allowed(service, fake, make_angler_user):
    fake.id_token = make_id_token(sub="brand-sub", email=None)
    link = await service.connect(await make_angler_user(), "code", "verifier")
    assert link.google_sub == "brand-sub"
    assert link.google_email is None


async def test_unknown_live_status_stored_as_null(service, fake, make_angler_user):
    fake.live = "unknown"
    link = await service.connect(await make_angler_user(), "code", "verifier")
    assert link.channel.live_enabled is None
    assert link.channel.live_checked_at is None


async def test_reconnect_updates_the_same_row(service, fake, make_angler_user, db_session):
    user = await make_angler_user()
    first = await service.connect(user, "code", "verifier")
    fake.access_token, fake.refresh_token = "ya29.second", "1//second"

    second = await service.connect(user, "code2", "verifier2")

    assert second.id == first.id
    assert len(await _links(db_session)) == 1
    assert get_token_cipher().decrypt(second.refresh_token_encrypted) == "1//second"


async def test_reconnect_to_a_different_channel_resets_live_preflight(
    service, fake, make_angler_user
):
    user = await make_angler_user()
    await service.connect(user, "code", "verifier")
    fake.channels = [channel_item("UC-other", "Other")]
    fake.live = "unknown"

    link = await service.connect(user, "code", "verifier")

    assert link.channel.youtube_channel_id == "UC-other"
    assert link.channel.title == "Other"
    assert link.channel.live_enabled is None


async def test_channel_held_by_another_user_is_rejected(service, make_angler_user):
    await service.connect(await make_angler_user(), "code", "verifier")

    with pytest.raises(ConnectRejected) as exc:
        await service.connect(await make_angler_user(), "code", "verifier")
    assert exc.value.code == YouTubeErrorCode.channel_in_use


async def test_disconnected_channel_can_be_claimed_by_another_user(service, make_angler_user):
    first = await make_angler_user()
    await service.connect(first, "code", "verifier")
    await service.disconnect(first)

    second = await make_angler_user()
    link = await service.connect(second, "code", "verifier")
    assert link.status == GoogleAccountStatus.active


async def test_channel_race_hits_the_unique_index(service, make_angler_user, monkeypatch):
    # Another user connects the channel between our ownership check and commit:
    # the partial unique index fires and the retry's re-check reports it.
    holder, latecomer = await make_angler_user(), await make_angler_user()
    await service.connect(holder, "code", "verifier")
    real = service.repo.active_channel_owner
    calls = {"n": 0}

    async def stale_once(channel_id):
        calls["n"] += 1
        return None if calls["n"] == 1 else await real(channel_id)

    monkeypatch.setattr(service.repo, "active_channel_owner", stale_once)

    with pytest.raises(ConnectRejected) as exc:
        await service.connect(latecomer, "code", "verifier")
    assert exc.value.code == YouTubeErrorCode.channel_in_use


async def test_connect_gives_up_after_a_second_lost_race(service, make_angler_user, monkeypatch):
    async def always_conflicts(*args, **kwargs):
        raise IntegrityError("insert", {}, Exception("conflict"))

    user = await make_angler_user()
    monkeypatch.setattr(service, "_save", always_conflicts)
    with pytest.raises(ConnectRejected) as exc:
        await service.connect(user, "code", "verifier")
    assert exc.value.code == YouTubeErrorCode.failed


async def test_disconnect_revokes_wipes_tokens_and_keeps_row(service, fake, make_angler_user):
    user = await make_angler_user()
    await service.connect(user, "code", "verifier")

    await service.disconnect(user)

    (revoke,) = fake.calls(REVOKE_URL)
    assert form(revoke) == {"token": "1//fake-refresh"}
    link = await service.get_link(user)
    assert link.status == GoogleAccountStatus.revoked
    assert link.access_token_encrypted is None
    assert link.refresh_token_encrypted is None
    assert link.channel.active is False
    assert link.channel.title == "Wade Fishes"  # kept for display


async def test_disconnect_survives_revoke_failure_and_is_idempotent(
    service, fake, make_angler_user, caplog
):
    user = await make_angler_user()
    await service.connect(user, "code", "verifier")
    fake.revoke_status = 500

    await service.disconnect(user)
    assert "revoked locally only" in caplog.text
    await service.disconnect(user)  # already revoked: no-op

    assert (await service.get_link(user)).status == GoogleAccountStatus.revoked
    assert len(fake.calls(REVOKE_URL)) == 1


async def test_disconnect_when_never_connected_is_noop(service, make_angler_user):
    await service.disconnect(await make_angler_user())


async def test_check_live_updates_on_definite_answer(service, fake, make_angler_user):
    user = await make_angler_user()
    await service.connect(user, "code", "verifier")
    fake.live = "disabled"

    link = await service.check_live(user)

    assert link.channel.live_enabled is False


async def test_check_live_unknown_keeps_previous_answer(service, fake, make_angler_user):
    user = await make_angler_user()
    first = await service.connect(user, "code", "verifier")
    checked_at = first.channel.live_checked_at
    fake.live = "unknown"

    link = await service.check_live(user)

    assert link.channel.live_enabled is True
    assert link.channel.live_checked_at == checked_at


async def test_check_live_when_not_connected(service, make_angler_user):
    with pytest.raises(NotConnected):
        await service.check_live(await make_angler_user())
