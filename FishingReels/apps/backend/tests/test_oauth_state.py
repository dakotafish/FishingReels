"""OAuthFlowState — pending state/verifier in the session."""

from app.api.oauth_state import OAuthFlowState


def _flow(session: dict, purpose: str = "login") -> OAuthFlowState:
    return OAuthFlowState(session, purpose=purpose)


def test_extra_cannot_clobber_state():
    session: dict = {}
    state, _ = _flow(session).begin(state="attacker", verifier="x")
    pending = _flow(session).consume(state)
    assert pending is not None
    assert pending.extra == {"state": "attacker", "verifier": "x"}


def test_begin_then_consume_returns_verifier_and_extra():
    session: dict = {}
    state, challenge = _flow(session).begin(next="/anglers")
    assert state and challenge

    pending = _flow(session).consume(state)

    assert pending is not None
    assert pending.verifier
    assert pending.extra == {"next": "/anglers"}


def test_consume_is_single_use():
    session: dict = {}
    state, _ = _flow(session).begin()
    assert _flow(session).consume(state) is not None
    assert _flow(session).consume(state) is None


def test_wrong_state_rejected_and_still_popped():
    session: dict = {}
    state, _ = _flow(session).begin()
    assert _flow(session).consume("forged") is None
    # Popped regardless, so the real state can't be replayed afterwards.
    assert _flow(session).consume(state) is None


def test_missing_state_rejected():
    session: dict = {}
    _flow(session).begin()
    assert _flow(session).consume(None) is None


def test_one_flows_state_cannot_complete_another():
    session: dict = {}
    state, _ = _flow(session, purpose="login").begin()
    assert _flow(session, purpose="youtube_connect").consume(state) is None


def test_flows_do_not_interfere():
    session: dict = {}
    youtube = _flow(session, purpose="youtube_connect")
    login = _flow(session, purpose="login")
    yt_state, _ = youtube.begin()
    login_state, _ = login.begin()

    assert login.consume(login_state) is not None
    assert youtube.consume(yt_state) is not None
