"""Ownership enforcement on mutating angler / stream-key endpoints.

Uses real signed session cookies (anon_client + sign_in) so the middleware
and current-user lookup are exercised end to end.
"""

import pytest

from app.models.angler import Angler
from app.models.enums import UserType
from app.models.user import AnglerUser
from tests.conftest import sign_in


@pytest.fixture
def make_owner(db_session, make_user):
    """A user who has claimed a fresh angler; returns (user, slug)."""

    async def _make(slug: str):
        user = await make_user()
        angler = Angler(display_name=slug.title(), slug=slug)
        db_session.add(angler)
        await db_session.flush()
        db_session.add(AnglerUser(user_id=user.id, angler_id=angler.id))
        await db_session.flush()
        return user, slug

    return _make


# --- anonymous ---------------------------------------------------------------


@pytest.mark.parametrize(
    "method,path",
    [
        ("post", "/api/anglers"),
        ("patch", "/api/anglers/someone"),
        ("post", "/api/anglers/someone/stream-keys"),
        ("get", "/api/anglers/someone/stream-keys"),
        ("delete", "/api/anglers/someone/stream-keys/00000000-0000-0000-0000-000000000000"),
    ],
)
async def test_anonymous_mutations_401(anon_client, method, path):
    kwargs = {"json": {"display_name": "X"}} if method in ("post", "patch") else {}
    resp = await getattr(anon_client, method)(path, **kwargs)
    assert resp.status_code == 401


async def test_public_reads_stay_anonymous(anon_client, make_owner):
    _, slug = await make_owner("public-pro")
    assert (await anon_client.get("/api/anglers")).status_code == 200
    assert (await anon_client.get(f"/api/anglers/{slug}")).status_code == 200
    assert (await anon_client.get("/api/streams")).status_code == 200


# --- owner vs. other user ----------------------------------------------------


async def test_owner_can_patch_own_profile(anon_client, make_owner):
    user, slug = await make_owner("owner-pro")
    sign_in(anon_client, user)

    resp = await anon_client.patch(f"/api/anglers/{slug}", json={"bio": "Bass nut"})

    assert resp.status_code == 200
    assert resp.json()["bio"] == "Bass nut"


async def test_owner_cannot_change_status(anon_client, make_owner):
    user, slug = await make_owner("status-pro")
    sign_in(anon_client, user)

    resp = await anon_client.patch(f"/api/anglers/{slug}", json={"status": "hidden"})
    assert resp.status_code == 403


async def test_user_cannot_patch_someone_elses_angler(anon_client, make_owner):
    _, victim_slug = await make_owner("victim-pro")
    attacker, _ = await make_owner("attacker-pro")
    sign_in(anon_client, attacker)

    resp = await anon_client.patch(f"/api/anglers/{victim_slug}", json={"bio": "pwned"})

    assert resp.status_code == 403
    assert (await anon_client.get(f"/api/anglers/{victim_slug}")).json()["bio"] is None


async def test_user_cannot_touch_someone_elses_stream_keys(anon_client, make_owner):
    victim, victim_slug = await make_owner("key-victim")
    sign_in(anon_client, victim)
    key_id = (await anon_client.post(f"/api/anglers/{victim_slug}/stream-keys")).json()["id"]

    attacker, _ = await make_owner("key-attacker")
    sign_in(anon_client, attacker)
    base = f"/api/anglers/{victim_slug}/stream-keys"
    assert (await anon_client.post(base)).status_code == 403
    assert (await anon_client.get(base)).status_code == 403
    assert (await anon_client.delete(f"{base}/{key_id}")).status_code == 403


async def test_owner_manages_own_stream_keys(anon_client, make_owner):
    user, slug = await make_owner("key-owner")
    sign_in(anon_client, user)
    base = f"/api/anglers/{slug}/stream-keys"

    key_id = (await anon_client.post(base)).json()["id"]
    assert (await anon_client.get(base)).status_code == 200
    assert (await anon_client.delete(f"{base}/{key_id}")).status_code == 204


async def test_unknown_slug_404_for_signed_in_user(anon_client, make_user):
    sign_in(anon_client, await make_user())
    resp = await anon_client.patch("/api/anglers/no-such-angler", json={"bio": "x"})
    assert resp.status_code == 404


# --- admin -------------------------------------------------------------------


async def test_non_admin_cannot_create_angler(anon_client, make_user):
    sign_in(anon_client, await make_user())
    resp = await anon_client.post("/api/anglers", json={"display_name": "Sneaky"})
    assert resp.status_code == 403


async def test_admin_can_create_and_manage_any_angler(anon_client, make_user, make_owner):
    _, slug = await make_owner("managed-pro")
    sign_in(anon_client, await make_user(user_type=UserType.admin))

    assert (await anon_client.post("/api/anglers", json={"display_name": "New Pro"})).status_code == 201
    assert (await anon_client.patch(f"/api/anglers/{slug}", json={"status": "hidden"})).status_code == 200
    assert (await anon_client.post(f"/api/anglers/{slug}/stream-keys")).status_code == 201
