from pydantic_settings import BaseSettings, SettingsConfigDict

# Name of the signed session cookie (SessionMiddleware in app/main.py; tests
# sign their own cookies under it).
SESSION_COOKIE_NAME = "castline_session"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    # Shared secret MediaMTX hook calls must present (X-Webhook-Secret header
    # or ?secret= query param). Required — the ingest pipeline is unusable
    # without it, so fail at startup like database_url.
    mediamtx_webhook_secret: str

    # Google OAuth client (Google Cloud console → Credentials). Required: sign-in
    # is unusable without them, so fail at startup like database_url.
    google_client_id: str
    google_client_secret: str
    # Origin the browser sees (the Vite edge in dev, nginx in prod). OAuth
    # redirect URIs are built from it rather than from request.url, because the
    # backend sits behind a proxy and sees its own internal host.
    public_base_url: str
    # Signs the session cookie. Rotating it logs everyone out.
    session_secret_key: str
    # Secure-only cookie. Defaults on; dev (plain-http localhost) and tests opt out.
    session_https_only: bool = True
    session_max_age_seconds: int = 14 * 24 * 3600

    @property
    def google_redirect_uri(self) -> str:
        return f"{self.public_base_url.rstrip('/')}/api/auth/google/callback"


settings = Settings()
