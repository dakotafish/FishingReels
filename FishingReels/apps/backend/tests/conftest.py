import base64
import json
import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from itsdangerous import TimestampSigner
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine
from sqlalchemy.pool import NullPool

from app.api.deps import get_current_user_optional, get_db, get_http_client
from app.core.config import SESSION_COOKIE_NAME, settings
from app.main import app
from app.models.enums import UserType
from app.models.angler import Angler
from app.models.user import AnglerUser, User
from tests.google_fakes import FakeGoogle

@pytest.fixture
async def client():
    """Bare ASGI client (no DB isolation) — for non-DB routes like /health."""
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac


@pytest.fixture
async def db_session():
    """A transactional AsyncSession that rolls back after the test.

    Uses a dedicated NullPool engine so connections are never pooled or reused
    across pytest-asyncio's per-test event loops (reuse corrupts the shared app
    engine with asyncpg "another operation is in progress" errors). The session
    runs inside a savepoint on an outer transaction that is rolled back on
    teardown — so even the service's real ``commit()`` calls (which become
    SAVEPOINT releases) are discarded. No dev-DB pollution.
    """
    engine = create_async_engine(settings.database_url, poolclass=NullPool)
    connection = await engine.connect()
    transaction = await connection.begin()
    session = AsyncSession(
        bind=connection,
        expire_on_commit=False,
        join_transaction_mode="create_savepoint",
    )
    try:
        yield session
    finally:
        await session.close()
        if transaction.is_active:
            await transaction.rollback()
        await connection.close()
        await engine.dispose()


@pytest.fixture
async def anon_client(db_session: AsyncSession):
    """ASGI client whose DB calls use the test's isolated rollback session.

    Overrides the app's ``get_db`` dependency to yield ``db_session``, so the
    service's commit()/refresh() run on the savepoint session and everything
    rolls back on teardown. No auth override: requests are anonymous unless the
    test signs in with ``sign_in`` (a real session cookie). https base URL so
    the Secure cookie flag can't silently drop cookies.
    """

    async def _override_get_db():
        yield db_session

    app.dependency_overrides[get_db] = _override_get_db
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="https://test") as ac:
        yield ac
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture
async def api_client(anon_client: AsyncClient):
    """``anon_client`` acting as an admin — for tests about resource behavior
    rather than authorization (authz tests use ``anon_client`` + ``sign_in``).

    The admin is a transient User (never persisted); admins skip the ownership
    lookup, so nothing needs it in the DB.
    """
    admin = User(id=uuid.uuid4(), google_sub="test-admin", email="admin@test",
                 user_type=UserType.admin)
    app.dependency_overrides[get_current_user_optional] = lambda: admin
    yield anon_client
    app.dependency_overrides.pop(get_current_user_optional, None)


def session_cookie(data: dict) -> str:
    """Sign ``data`` exactly as Starlette's SessionMiddleware does."""
    payload = base64.b64encode(json.dumps(data).encode("utf-8"))
    return TimestampSigner(settings.session_secret_key).sign(payload).decode("utf-8")


def sign_in(client: AsyncClient, user: User) -> None:
    """Give ``client`` a real signed session for ``user`` (must be persisted)."""
    client.cookies.set(SESSION_COOKIE_NAME, session_cookie({"user_id": str(user.id)}))


@pytest.fixture
def make_user(db_session: AsyncSession):
    """Factory persisting a User (flush only — rolled back on teardown)."""

    async def _make(user_type: UserType = UserType.angler, **fields) -> User:
        sub = fields.pop("google_sub", f"sub-{uuid.uuid4()}")
        user = User(google_sub=sub, email=fields.pop("email", f"{sub}@example.com"),
                    user_type=user_type, **fields)
        db_session.add(user)
        await db_session.flush()
        return user

    return _make


@pytest.fixture
def make_angler_user(db_session: AsyncSession, make_user):
    """Factory persisting a User who has claimed an Angler profile."""

    async def _make(**fields) -> User:
        user = await make_user(**fields)
        angler = Angler(id=uuid.uuid4(), display_name="Test Angler",
                        slug=f"angler-{uuid.uuid4().hex[:8]}")
        db_session.add(angler)
        db_session.add(AnglerUser(user_id=user.id, angler_id=angler.id))
        await db_session.flush()
        return user

    return _make


@pytest.fixture
def fake_google():
    """Route the app's outbound HTTP to a ``FakeGoogle``; yields it so tests can
    set its behaviour and inspect the requests it saw."""
    fake = FakeGoogle()

    async def _client():
        async with fake.http_client() as client:
            yield client

    app.dependency_overrides[get_http_client] = _client
    yield fake
    app.dependency_overrides.pop(get_http_client, None)
