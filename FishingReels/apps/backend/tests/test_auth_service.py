"""AuthService — sign-in upsert, first-login provisioning, admin claim ops."""

import pytest
from sqlalchemy import select

from app.models.angler import Angler
from app.models.enums import AnglerStatus, UserType
from app.models.stream_key import AnglerStreamKey, StreamKey
from app.models.user import AnglerUser, User
from app.repositories.angler import AnglerRepository
from app.repositories.user import UserRepository
from app.services.auth_service import AdminActionError, AuthService, safe_next_path
from app.integrations.google.oauth import GoogleIdentity


def _identity(**overrides) -> GoogleIdentity:
    fields = dict(
        sub="sub-wade",
        email="wade@example.com",
        email_verified=True,
        name="Wade Fisher",
        picture="https://pics/wade",
    )
    fields.update(overrides)
    return GoogleIdentity(**fields)


@pytest.fixture
def service(db_session):
    return AuthService(
        user_repo=UserRepository(db_session),
        angler_repo=AnglerRepository(db_session),
        db=db_session,
    )


async def test_first_sign_in_creates_user_angler_and_claim(service, db_session):
    user = await service.sign_in(_identity())

    assert user.google_sub == "sub-wade"
    assert user.user_type == UserType.angler
    assert user.last_login_at is not None
    angler = await service.get_angler(user)
    assert angler is not None
    assert angler.slug == "wade-fisher"
    assert angler.display_name == "Wade Fisher"
    assert angler.avatar_url == "https://pics/wade"


async def test_returning_user_with_changed_email_is_not_duplicated(service, db_session):
    first = await service.sign_in(_identity())
    again = await service.sign_in(_identity(email="wade@newmail.com", name="Wade F."))

    assert again.id == first.id
    assert again.email == "wade@newmail.com"
    assert again.display_name == "Wade F."
    users = (await db_session.scalars(select(User).where(User.google_sub == "sub-wade"))).all()
    assert len(users) == 1
    links = (await db_session.scalars(select(AnglerUser).where(AnglerUser.user_id == first.id))).all()
    assert len(links) == 1


async def test_returning_user_keeps_their_edited_angler(service, db_session):
    user = await service.sign_in(_identity())
    angler = await service.get_angler(user)
    angler.display_name = "Captain Wade"
    await db_session.flush()

    await service.sign_in(_identity(name="Someone Else"))

    assert (await service.get_angler(user)).display_name == "Captain Wade"


async def test_same_email_different_sub_is_a_different_user(service):
    a = await service.sign_in(_identity(sub="sub-a"))
    b = await service.sign_in(_identity(sub="sub-b"))

    assert a.id != b.id
    assert (await service.get_angler(a)).slug != (await service.get_angler(b)).slug


async def test_name_missing_falls_back_to_email_local_part(service):
    user = await service.sign_in(_identity(name=None, email="bassmaster@example.com"))
    assert (await service.get_angler(user)).slug == "bassmaster"


async def test_slug_collision_race_retries(service, monkeypatch):
    # Someone already holds "wade-fisher" but slug_exists misses it once (the
    # race window) — the unique constraint fires and sign_in retries.
    await service.sign_in(_identity(sub="sub-first"))
    real = service.angler_repo.slug_exists
    calls = {"n": 0}

    async def flaky_exists(slug):
        calls["n"] += 1
        return False if calls["n"] == 1 else await real(slug)

    monkeypatch.setattr(service.angler_repo, "slug_exists", flaky_exists)
    user = await service.sign_in(_identity(sub="sub-second"))

    assert (await service.get_angler(user)).slug == "wade-fisher-2"


async def test_concurrent_first_login_reuses_winner(service, db_session, monkeypatch):
    # The lookup misses (another request is mid-insert), then the other request
    # commits first: our insert hits uq_user_google_sub and the retry finds it.
    # Capture the id now: the retry's rollback expires loaded objects.
    winner_id = (await service.sign_in(_identity())).id
    real = service.user_repo.get_by_google_sub
    calls = {"n": 0}

    async def stale_lookup(sub):
        calls["n"] += 1
        return None if calls["n"] == 1 else await real(sub)

    monkeypatch.setattr(service.user_repo, "get_by_google_sub", stale_lookup)
    user = await service.sign_in(_identity())

    assert user.id == winner_id


async def test_can_manage(service, db_session):
    owner = await service.sign_in(_identity(sub="owner"))
    other = await service.sign_in(_identity(sub="other", name="Other"))
    angler = await service.get_angler(owner)

    assert await service.can_manage(owner, angler) is True
    assert await service.can_manage(other, angler) is False
    other.user_type = UserType.admin
    assert await service.can_manage(other, angler) is True


# --- admin ops ---------------------------------------------------------------


async def _seeded_angler(db_session, slug="seeded-pro") -> Angler:
    angler = Angler(display_name="Seeded Pro", slug=slug, status=AnglerStatus.active)
    db_session.add(angler)
    await db_session.flush()
    return angler


async def test_make_admin(service):
    user = await service.sign_in(_identity())
    await service.make_admin("wade@example.com")
    assert user.user_type == UserType.admin


async def test_make_admin_unknown_email(service):
    with pytest.raises(AdminActionError):
        await service.make_admin("nobody@example.com")


async def test_link_angler_replaces_unused_auto_profile(service, db_session):
    user = await service.sign_in(_identity())
    auto = await service.get_angler(user)
    seeded = await _seeded_angler(db_session)

    await service.link_angler("wade@example.com", "seeded-pro")

    assert (await service.get_angler(user)).id == seeded.id
    assert await db_session.get(Angler, auto.id) is None  # discarded


async def test_link_angler_refuses_when_auto_profile_has_activity(service, db_session):
    user = await service.sign_in(_identity())
    auto = await service.get_angler(user)
    key = StreamKey(key="k" * 32)
    db_session.add(key)
    await db_session.flush()
    db_session.add(AnglerStreamKey(angler_id=auto.id, stream_key_id=key.id))
    await db_session.flush()
    await _seeded_angler(db_session)

    with pytest.raises(AdminActionError, match="streams or stream keys"):
        await service.link_angler("wade@example.com", "seeded-pro")
    assert (await service.get_angler(user)).id == auto.id


async def test_link_angler_refuses_claimed_target(service, db_session):
    await service.sign_in(_identity(sub="a", email="a@example.com", name="Alpha"))
    other = await service.sign_in(_identity(sub="b", email="b@example.com", name="Bravo"))
    taken = await service.get_angler(other)

    with pytest.raises(AdminActionError, match="already claimed"):
        await service.link_angler("a@example.com", taken.slug)


async def test_link_angler_unknown_slug(service):
    await service.sign_in(_identity())
    with pytest.raises(AdminActionError, match="No angler"):
        await service.link_angler("wade@example.com", "ghost")


# --- safe_next_path ----------------------------------------------------------


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("/anglers/wade", "/anglers/wade"),
        ("/streams?status=live", "/streams?status=live"),
        (None, "/"),
        ("", "/"),
        ("//evil.com", "/"),
        ("/\\evil.com", "/"),
        ("https://evil.com", "/"),
        ("javascript:alert(1)", "/"),
        ("evil.com", "/"),
        ("/foo\nSet-Cookie: x", "/"),
    ],
)
def test_safe_next_path(raw, expected):
    assert safe_next_path(raw) == expected
