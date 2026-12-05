"""Domain errors for the YouTube integration.

Each error carries a stable ``code``. ``YouTubeErrorCode`` lists the codes the
connect flow can put in ``/settings?youtube_error=<code>`` — a contract with the
frontend's ``lib/oauth-messages.ts``, so add new ones on both sides together.
``NotConnected`` is reported over JSON only (HTTP 409), never in a URL.
"""

from enum import StrEnum


class YouTubeErrorCode(StrEnum):
    # Flow-level (raised by the route, not the service).
    cancelled = "cancelled"
    invalid_request = "invalid_request"
    failed = "failed"
    # Service-level.
    no_angler = "no_angler"
    no_refresh_token = "no_refresh_token"
    missing_scope = "missing_scope"
    no_channel = "no_channel"
    channel_in_use = "channel_in_use"


class YouTubeIntegrationError(Exception):
    code: str = YouTubeErrorCode.failed

    def __init__(self, code: str | None = None) -> None:
        if code is not None:
            self.code = code
        super().__init__(self.code)


class ConnectRejected(YouTubeIntegrationError):
    """The connect attempt can't complete: the grant Google returned is
    unusable (no refresh token, scope unticked, no channel), the channel is
    taken, or the save lost every retry."""


class NoAnglerProfile(YouTubeIntegrationError):
    """Only users with a claimed angler profile can connect YouTube."""

    code = YouTubeErrorCode.no_angler


class NotConnected(YouTubeIntegrationError):
    """No usable grant: never connected, disconnected, or revoked (by Google,
    or because its tokens can no longer be decrypted)."""

    code = "not_connected"
