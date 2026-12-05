from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware

from app.api.routes import (
    anglers,
    auth,
    health,
    integrations_youtube,
    mediamtx_hooks,
    stream_keys,
    streams,
)
from app.core.config import SESSION_COOKIE_NAME, settings
from app.core.logging import install_log_redaction

install_log_redaction()

app = FastAPI(title="FishingReels API")

# Signed-cookie session (itsdangerous). Holds only the user id plus short-lived
# OAuth state — no tokens. SameSite=lax: the Google callback is a top-level GET
# (cookie sent), while cross-site POST/PATCH never carry it (CSRF defence).
app.add_middleware(
    SessionMiddleware,
    secret_key=settings.session_secret_key,
    session_cookie=SESSION_COOKIE_NAME,
    max_age=settings.session_max_age_seconds,
    same_site="lax",
    https_only=settings.session_https_only,
)


@app.get("/")
async def root() -> dict[str, str]:
    return {"status": "ok"}


app.include_router(health.router, prefix="/api")
app.include_router(auth.router, prefix="/api")
app.include_router(anglers.router, prefix="/api")
app.include_router(stream_keys.router, prefix="/api")
app.include_router(streams.router, prefix="/api")
app.include_router(mediamtx_hooks.router, prefix="/api")
app.include_router(integrations_youtube.router, prefix="/api")
