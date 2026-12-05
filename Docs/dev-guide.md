# Dev Guide

Quick reference for common developer tasks. Most commands assume you're in `FishingReels/` unless noted.

For the full Make target list and quick-start, see [`../FishingReels/README.md`](../FishingReels/README.md).

---

## Spinning things up

| Want                          | Run                          |
|-------------------------------|------------------------------|
| Full dev stack (Vite edge)    | `make up`                    |
| Prod-like local (nginx edge)  | `make prod-up`               |
| Tail logs                     | `make logs` / `make prod-logs` |
| Tear down                     | `make down` / `make prod-down` |

## Adding dependencies

After ANY dep change, the named volumes (`backend_venv`, `frontend_node_modules`) cache the OLD packages — run `make clean && make up` to refresh.

**Python (backend):**

```bash
cd FishingReels/apps/backend
uv add <package>                # runtime dep
uv add --group dev <package>    # dev dep
```

**Node (frontend):**

```bash
cd FishingReels/apps/frontend
npm install <package>           # runtime dep
npm install -D <package>        # dev dep
```

## Database migrations

```bash
# Create after editing a SQLAlchemy model:
docker compose exec backend alembic revision --autogenerate -m "<msg>"

# Apply:
make migrate

# Check current head:
docker compose exec backend alembic current
```

## OpenAPI type sync

After changing a FastAPI route shape:

```bash
make gen-api    # regenerates apps/frontend/src/api/types.ts
```

Stack must be up (`make up`) so the backend's `/openapi.json` is reachable.

## Issuing a stream key

Each angler publishes with a personal key — the MediaMTX path/SRT streamid is `publish:<key>`, and publishes with unknown or revoked keys are rejected at the door.

```bash
curl -s -X POST localhost:8000/api/anglers/<slug>/stream-keys             # mint
curl -s localhost:8000/api/anglers/<slug>/stream-keys                     # list
curl -s -X DELETE localhost:8000/api/anglers/<slug>/stream-keys/<key-id>  # revoke
```

The full secret appears **once**, in the mint response — save it then. Listings carry metadata plus a `key_hint` (last 4 chars) only. Lost key → mint a replacement and revoke the old one (revocation is a status flip, so an in-flight stream can still close out cleanly).

## Going live (and faking it)

**Real phone (Moblin):** SRT URL `srt://<host>:8890`, streamid `publish:<key>` — where `<key>` is the `key` value from the mint response above ("Issuing a stream key"), saved at mint time since it's only shown once. Example: key `xK3vR9_...gU` → streamid `publish:xK3vR9_...gU`. The codec **must be H.264/AVC + AAC — not HEVC**: the packager is a pure remux (`-c copy`), and HEVC HLS won't play in hls.js/most browsers.

**Fake publisher (no phone needed)** — runs inside the MediaMTX container, which ships ffmpeg:

```bash
docker compose exec mediamtx ffmpeg -re \
  -f lavfi -i testsrc2=size=1280x720:rate=30 \
  -f lavfi -i 'sine=frequency=440:sample_rate=48000' \
  -c:v libx264 -preset ultrafast -tune zerolatency -g 60 -b:v 1500k \
  -c:a aac -b:a 128k \
  -f mpegts 'srt://127.0.0.1:8890?streamid=publish:<KEY>'
```

Watch at http://localhost:5173/streams — you can scrub back to the start while live (the playlist is event-style, ~15–20s behind real time). Stop the publisher (`q` / Ctrl-C) and the same watch URL plays as the VOD.

Under the hood: the auth hook gates the publish → `/ready` creates the `Stream` row → ffmpeg writes `./data/hls/<stream-id>/` → on stop, `#EXT-X-ENDLIST` is appended and the row is marked `ended`.

**Reconnects:** publishing again with the same key (e.g. Moblin retrying after a network drop) takes over the MediaMTX path — the old `Stream` row is swept to `ended` and a fresh row + recording dir starts. One key, many sessions, each its own VOD.

**Debugging the hooks:**

```bash
docker compose logs -f mediamtx backend   # auth rejections + hook script stderr
ls data/hls/.sessions/                    # one file per in-flight session (key -> stream id)
# exercise a hook by hand:
curl -X POST localhost:8000/api/internal/mediamtx/ready \
  -H "X-Webhook-Secret: <your MEDIAMTX_WEBHOOK_SECRET>" \
  -H 'Content-Type: application/json' -d '{"path":"<key>"}'
```

## Google sign-in (local setup)

Sign-in needs a real Google OAuth client:

1. In the Google Cloud console, open **APIs & Services → Credentials → Create credentials → OAuth client ID** and choose **Web application**.
2. Add `http://localhost:5173/api/auth/google/callback` as an authorized redirect URI. Add the prod origin's equivalent too.
3. Put the client ID and secret in `.env` as `GOOGLE_CLIENT_ID` and `GOOGLE_CLIENT_SECRET`. Then run `docker compose up -d backend`.
4. Visit `http://localhost:5173` and click **Sign in**.

Your first sign-in creates your `User`, an `Angler` profile (slugged from your Google name) and the claim linking them.

Notes:
- The redirect URI is `${PUBLIC_BASE_URL}/api/auth/google/callback`. Always sign in through the edge (`:5173` in dev), not the backend port.
- Phase 1 asks only for `openid email profile`. Those scopes are non-sensitive, so the consent screen needs no Google verification.
- **Moving from a personal Cloud project to the Castline one?** Follow [`google-cloud-project-migration.md`](google-cloud-project-migration.md).

## Connecting YouTube (local setup)

Builds on the sign-in setup above, **in the same Google Cloud project** (https://console.cloud.google.com). To check you're in the right one: the number before the first `-` in `GOOGLE_CLIENT_ID` is the project number, and it must match **Project number** on the console's **Cloud overview → Dashboard** (or switch with the project picker, top left).

Google keeps renaming console menus. The older name for each is given in brackets.

1. **Enable the API.** Search the console for **YouTube Data API v3** (or **APIs & Services → Library**) and click **Enable**.
2. **Add the redirect URI.** **APIs & Services → Credentials** (or **Google Auth Platform → Clients**). Open your OAuth client, and under **Authorized redirect URIs** click **+ Add URI**, paste the URI exactly, then **Save**:
   ```
   http://localhost:5173/api/integrations/youtube/callback
   ```
   That's `http`, port `5173`, and no trailing slash. Add the prod origin's equivalent too. Changes can take a few minutes to apply.
3. **Add the scope.** **Google Auth Platform → Data Access** (or **OAuth consent screen → Edit app → Scopes**). Click **Add or remove scopes**, filter for `youtube.force-ssl` (or paste `https://www.googleapis.com/auth/youtube.force-ssl` under **Manually add scopes**), then **Update** and **Save**. It's listed under *sensitive scopes*, which is expected.
4. **Add test users.** **Google Auth Platform → Audience** (or **OAuth consent screen → Test users**). Leave **Publishing status** on **Testing**. Click **+ Add users** and add every Google account you'll connect with. For a Brand Account channel, add the personal account you log in with.
5. **Try it.** Sign in at `http://localhost:5173`, open **Settings** from the avatar menu, and click **Connect YouTube**. Google shows a **"Google hasn't verified this app"** warning. That's normal in Testing: click **Continue**, approve, and you land back on Settings with *YouTube connected.*

While the consent screen is in **Testing** status:
- Only listed test users can connect.
- **Refresh tokens expire after 7 days.** The next refresh then fails with `invalid_grant`, the link flips to *revoked*, and Settings offers **Reconnect**. That's the expected path, not a bug. Long-lived tokens need Google's verification of the sensitive scope.

**Troubleshooting:**

| Symptom | Cause / fix |
|---|---|
| `Error 400: redirect_uri_mismatch` | The URI in step 2 doesn't match exactly, or hasn't propagated yet. Re-check it and wait a few minutes. |
| "Access blocked … has not completed the Google verification process" | The account isn't a test user (step 4). |
| Settings: "That Google account has no YouTube channel" | That account never created one: youtube.com → avatar → **Create a channel**. Then connect again. |
| Settings: "Castline needs permission to manage your YouTube live streams" | The YouTube box was unticked on the consent screen. Connect again and leave it ticked. |
| Settings: "Live streaming not enabled" | Enable it in YouTube Studio (**Create → Go live**; may need phone verification, up to 24 h the first time), then **Check again**. |
| **Reconnect** shown about a week later | The 7-day Testing-mode token expiry above. Reconnect. |

**Before real users can connect** (not needed for development):
- The consent screen must be **published** and the `youtube.force-ssl` scope **verified** by Google. That needs a privacy policy URL, terms URL, verified ownership of the domain, a justification for the scope, and a demo video of the connect flow.
- Until then, the app is capped at 100 users, and refresh tokens keep expiring every 7 days.
- Register the prod redirect URIs (both callbacks) on the same OAuth client.

Notes:
- **Disconnect revokes at Google, per Cloud project.** That drops every scope the user granted Castline, sign-in's included, so their next sign-in shows the consent screen again. They stay signed in here, because our session cookie doesn't depend on Google tokens.
- **The connected account can differ from the signed-in one** (e.g. a Brand Account channel), so `GoogleAccountLink.google_sub` needn't match `User.google_sub`.
- **"Live streaming enabled" is a best guess.** It comes from a 1-quota-unit `liveStreams.list` probe. Enabling live streaming on a channel happens on YouTube and can take 24 hours the first time; **Check again** re-probes.
- **Encryption key:** `TOKEN_ENCRYPTION_KEY` is required. Generate one with `python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"`. To rotate it, prepend a new key (`NEW,OLD`) and keep the old one until stored tokens are re-encrypted. Losing every key means everyone has to reconnect: the link flips to *revoked* on next use.
- **Streaming code gets tokens from `GoogleTokenProvider.get_valid_access_token(link)`,** never by decrypting columns itself. The provider refreshes lazily under a row lock and handles `invalid_grant`. Tokens that no longer decrypt (a key was dropped from `TOKEN_ENCRYPTION_KEY`) also flip the link to revoked, so the user is asked to reconnect.

**Admin commands** (the user must have signed in once):

```bash
docker compose exec backend python -m app.cli make-admin you@example.com
# Move a user's claim onto an existing (e.g. seeded) profile. This discards their
# auto-created profile, but only if it has no streams or keys.
docker compose exec backend python -m app.cli link-angler you@example.com wade-fisher
```

**Who can do what:** anyone can read the public `GET`s. Owners can `PATCH` their own angler (except `status`) and manage its stream keys. Admins can create anglers, change `status`, and manage any angler.

## Frontend components (shadcn)

```bash
cd FishingReels/apps/frontend
npx shadcn@latest add <component>
```

If it fails with `ERESOLVE` (the TypeScript 6 peer-dep conflict), run it as `npm_config_legacy_peer_deps=true npx shadcn add <component>`. **Check the generated import:** shadcn 4.8 has been seen writing `import { cn } from "cn"` and installing an unrelated `cn` npm package. Fix the import to `@/lib/utils` and run `npm uninstall cn`.

Components land in `src/components/ui/`. Browse the catalog: https://ui.shadcn.com/docs/components

## Running tests

```bash
make test            # backend pytest in container, against the dockerized Postgres
make test-frontend   # frontend Vitest suite in the frontend container
```

Backend auth fixtures (`tests/conftest.py`):
- `api_client` acts as a **transient admin** (an override on `get_current_user_optional`). Use it for tests about what an endpoint does.
- `anon_client` is anonymous. Pair it with `make_user` and `sign_in(client, user)`, which sets a real signed session cookie, for tests about who may call an endpoint.
- `make_angler_user` persists a user who has claimed an angler profile (needed to connect YouTube).
- Google itself is faked by `FakeGoogle` (`tests/google_fakes.py`). It routes by URL across the token (exchange and refresh), revoke, `channels.list` and `liveStreams.list` endpoints, records every request, and fails loudly on any other URL. The `fake_google` fixture (`conftest.py`) wires it into the app via `get_http_client`. Set behaviour through attributes, e.g. `fake_google.refresh_status = 400` for `invalid_grant`, and inspect calls with `fake_google.calls(TOKEN_URL)`. `tests/youtube_helpers.py` builds the YouTube service and token provider directly for service-level tests.

Frontend tests use **Vitest + React Testing Library** (jsdom). Run directly on the host with `cd apps/frontend && npm run test` (or `npm run test:watch` while developing). Tests live next to the code they cover as `*.test.ts(x)`.

## Debugging

```bash
make logs                                # tail all dev services
make prod-logs                           # tail all prod services
docker compose logs -f <svc>             # tail one service
make shell-backend                       # bash in backend container
make shell-db                            # psql against dev DB
docker compose exec <svc> <cmd>          # one-off command in any container
```

## Common gotchas

- **Named volume staleness.** After editing `pyproject.toml` or `package.json`, run `make clean` before `make up` — otherwise the `backend_venv` / `frontend_node_modules` named volumes still hold the old deps.
- **`DATABASE_URL` is required.** There is no SQLite fallback — the backend reads `DATABASE_URL` (from `.env` in the container) and fails fast if it's unset. Run tests via `make test` so they hit the dockerized Postgres.
- **`.env` is gitignored.** New devs run `cp .env.example .env` once during setup.
- **`MEDIAMTX_WEBHOOK_SECRET` is required.** The backend fails at startup without it (same fail-fast policy as `DATABASE_URL`). Existing setups: copy the new var from `.env.example` into your `.env`, then `docker compose up -d backend` so the container picks it up.
- **Google/session settings are required.** `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `PUBLIC_BASE_URL` and `SESSION_SECRET_KEY` must all be set or the backend fails at startup. Existing setups: copy the block from `.env.example` into `.env`, then run `docker compose up -d backend`.
- **`TOKEN_ENCRYPTION_KEY` is required** (a Fernet key, validated at startup). Existing setups pulling the YouTube change need to:
  1. copy the key from `.env.example` into `.env` (or generate your own);
  2. run `make clean && make up` to pick up the new `cryptography` dependency;
  3. run `make migrate` to create the `google_account_link` / `youtube_channel` tables.
- **`SESSION_HTTPS_ONLY` defaults to true.** Over plain http (localhost dev, or a prod-like stack without TLS), set it to `false`. Otherwise the browser drops the Secure cookie and sign-in silently "doesn't stick".
- **`"user"` is a reserved word in Postgres.** In `psql`, write `select * from "user";` (with the quotes). SQLAlchemy quotes it automatically.
- **Sign-in and Connect YouTube must be full-page navigations.** Use `<a href="/api/auth/google/login">` / `<a href="/api/integrations/youtube/connect">`, never `fetch`, because the OAuth redirect chain can't be followed by XHR.
- **Lucide v1 has no brand icons** (no `Youtube`, `Github`, …). Use a neutral glyph; brand colors would break the Castline palette anyway.
- **`docker-compose.override.yml`** is auto-loaded for `make up` but NOT for `make prod-up` (which passes explicit `-f` flags). Dev-only ports / bind mounts / `--reload` belong in the override.
- **Adding a new compose service:** put shared definition in `docker-compose.yml`, dev-only concerns (ports, source mounts, env) in `docker-compose.override.yml`, prod-only concerns in `docker-compose.prod.yml`.
- **TypeScript peer-dep conflicts** (e.g., when adding a TS-related dep that pins `typescript@^5`): use `npm install --legacy-peer-deps <pkg>`. The Dockerfile already passes this flag to `npm ci`.
