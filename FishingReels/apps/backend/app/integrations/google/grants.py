"""The OAuth grants Castline requests from Google.

Two grants on one OAuth client, deliberately kept apart: sign-in asks only for
non-sensitive identity scopes (no verification, no user cap), while the YouTube
grant asks for a sensitive scope and an offline refresh token.
"""

from app.integrations.google.oauth import GrantSpec

YOUTUBE_SCOPE = "https://www.googleapis.com/auth/youtube.force-ssl"


def login_grant(redirect_uri: str) -> GrantSpec:
    # Identity needs no refresh token, so don't ask for one.
    return GrantSpec(
        scopes=("openid", "email", "profile"),
        redirect_uri=redirect_uri,
        access_type="online",
        prompt="select_account",
    )


def youtube_grant(redirect_uri: str) -> GrantSpec:
    # prompt=consent is load-bearing: without it Google issues a refresh token
    # only on the first-ever consent, so a reconnect would silently get none.
    # openid+email identify the connected account (it may be a Brand Account,
    # not the signed-in one). force-ssl alone covers channels.list and every
    # liveBroadcasts/liveStreams call phase 3 needs.
    return GrantSpec(
        scopes=("openid", "email", YOUTUBE_SCOPE),
        redirect_uri=redirect_uri,
        access_type="offline",
        prompt="consent",
        include_granted_scopes=True,
    )
