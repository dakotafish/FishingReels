"""Errors raised by the Google adapters.

``GrantRevoked`` and ``GoogleUnavailable`` are siblings of ``GoogleAuthError``,
not subclasses, so a caller handling one never swallows the others by accident.
"""


class GoogleError(Exception):
    """Base for every Google adapter failure."""


class GoogleAuthError(GoogleError):
    """Google rejected an authorization-code exchange, or its response (e.g.
    the id_token) didn't check out."""


class GrantRevoked(GoogleError):
    """The refresh token is dead (``invalid_grant``): revoked by the user,
    expired, or displaced. Only a fresh consent fixes it."""


class GoogleUnavailable(GoogleError):
    """Transport failure, timeout, or 5xx — transient; retrying may succeed."""


class GoogleApiError(GoogleError):
    """A Data API call returned a non-2xx we don't classify further."""

    def __init__(self, status: int, reason: str | None) -> None:
        super().__init__(f"Google API error {status} ({reason or 'no reason'})")
        self.status = status
        self.reason = reason
