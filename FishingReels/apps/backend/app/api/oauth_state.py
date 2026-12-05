"""Pending OAuth state in the session: CSRF ``state`` + PKCE verifier.

Shared by every authorization-code flow (sign-in, YouTube connect) so the
security-sensitive part — generate, store, pop once, constant-time compare —
exists exactly once. What each flow does around it (where it redirects, what
the callback does with the result) stays in its own route.

Each flow (``purpose``) gets its own session key, so starting one flow in
another tab never clobbers the other's in-flight state, and one flow's state
can never complete another's callback.
"""

import secrets
from collections.abc import MutableMapping
from dataclasses import dataclass
from typing import Any

from app.integrations.google.oauth import new_pkce_pair


@dataclass(frozen=True)
class PendingOAuth:
    verifier: str
    extra: dict[str, Any]


class OAuthFlowState:
    def __init__(self, session: MutableMapping[str, Any], *, purpose: str) -> None:
        self._session = session
        self._key = f"oauth:{purpose}"

    def begin(self, **extra: Any) -> tuple[str, str]:
        """Store fresh state + verifier (plus ``extra``, e.g. a ``next`` path).
        Returns ``(state, code_challenge)`` for the authorize URL."""
        state = secrets.token_urlsafe(32)
        verifier, challenge = new_pkce_pair()
        self._session[self._key] = {"state": state, "verifier": verifier, "extra": extra}
        return state, challenge

    def consume(self, state: str | None) -> PendingOAuth | None:
        """Pop the pending flow and return it if ``state`` matches; else None.

        Always pops first: state and verifier are single-use whatever happens
        next, so a replayed or forged callback can't reuse them.
        """
        pending = self._session.pop(self._key, None)
        if (
            not isinstance(pending, dict)
            or not state
            or not isinstance(pending.get("verifier"), str)
            or not isinstance(pending.get("extra"), dict)
            or not secrets.compare_digest(state, str(pending.get("state", "")))
        ):
            return None
        return PendingOAuth(verifier=pending["verifier"], extra=pending["extra"])
