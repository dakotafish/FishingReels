# Tech Stack

The tools and frameworks chosen for the FishingReels project, with a brief note on why each was selected. For the higher-level directory layout and how these pieces fit together, see [the project structure design](Project-structure-design.md).

This document is a living reference — update it when a tool choice changes.

---

## Backend

### Python 3.12+
`requires-python = ">=3.12"` in `pyproject.toml`. The host venv resolves to whatever modern Python is installed (3.14 on the current dev machine); the container `Dockerfile` pins to `python:3.12-slim` for predictable production behavior.

### uv — package manager and venv tool
**Choice:** `uv` (astral-sh/uv) for dependency resolution, locking, and virtualenv management.
**Why:** Fast (Rust-based), single tool replacing pip + pip-tools + virtualenv. Reads `pyproject.toml` natively (PEP 621/735) and produces `uv.lock` for reproducible installs.
**Alternative considered:** Poetry — slower, older tooling model.

### FastAPI — web framework
**Choice:** FastAPI for the HTTP API.
**Why:** First-class async support, auto-generated OpenAPI schema (which we use to generate TypeScript types for the frontend), Pydantic-based request/response validation.

### SQLAlchemy 2 (async) — ORM
**Choice:** SQLAlchemy 2.x with the async session API.
**Why:** Most mature Python ORM, with first-class async support since 2.0. Pairs cleanly with FastAPI's async handlers.

### asyncpg — DB driver
**Choice:** `asyncpg` against PostgreSQL in every environment — dev, tests, and prod.
**Why:** A single driver and dialect everywhere means tests exercise the same database behavior as production, with no SQLite/Postgres dialect gaps to mask bugs. Dev and tests run against the dockerized Postgres; `DATABASE_URL` is required (no fallback driver).

### Alembic — migrations
**Choice:** Alembic with the async template (`alembic init -t async`).
**Why:** Standard SQLAlchemy companion; integrates directly with our async engine.

### pydantic-settings — config
Type-safe settings loaded from `.env` / environment variables, validated at startup.

### Google sign-in — httpx + Starlette SessionMiddleware (itsdangerous)
**Choice:** Google is the only account system (no passwords). The OAuth 2.0 authorization-code flow (with PKCE) is implemented directly against Google's documented REST endpoints using **`httpx`** (a runtime dependency). Sessions are a **signed cookie** via Starlette's `SessionMiddleware`, which needs **`itsdangerous`**.
**Why:** `google-api-python-client` / `google-auth-oauthlib` are synchronous and would block the event loop in an async-everywhere backend; the flow needs only the token endpoint, so `httpx` is simpler and testable with `httpx.MockTransport`. The `id_token` arrives server-to-server over TLS from Google's token endpoint, so (per Google's docs) no local signature verification or JWKS handling is needed; `aud`/`iss`/`exp` are still checked. A signed cookie needs no session table.
**Trade-off:** a signed cookie can't be revoked server-side. Logout clears it, but a copied cookie stays valid until it expires (14 days) unless the user row is deleted or `SESSION_SECRET_KEY` is rotated (which logs everyone out).
**Alternative considered:** `authlib`. Revisit it if tokens ever arrive via the browser (needs JWKS verification).

### YouTube connection — httpx + cryptography (Fernet)
**Choice:** the YouTube grant and the YouTube Data API v3 calls also use plain **`httpx`** (same reasons as sign-in: Google's SDKs are synchronous, and we need a handful of REST calls). Stored OAuth tokens are encrypted with **`cryptography`**'s `MultiFernet`, keyed by `TOKEN_ENCRYPTION_KEY` (comma-separated; the first key encrypts, all decrypt).
**Why:** a refresh token is a long-lived credential for someone else's YouTube channel; Fernet is authenticated symmetric encryption with a one-line API, and `MultiFernet` makes key rotation a config change (prepend the new key, keep the old one until stored ciphertext has been re-encrypted — a one-off job with `MultiFernet.rotate`, to write when first needed).
**Scope:** `youtube.force-ssl` alone — it covers `channels.list` and every `liveBroadcasts` / `liveStreams` call simulcast will need, so streaming won't require re-consent. It's a *sensitive* (not restricted) scope: Google verification needs a privacy policy and demo video, but no security assessment.

### pytest + pytest-asyncio + httpx — testing
`asyncio_mode = "auto"` removes per-test `@pytest.mark.asyncio` boilerplate. Tests drive FastAPI via `httpx.AsyncClient` + `ASGITransport` — no real server needed. Outbound Google calls are faked by overriding the `get_http_client` dependency with an `httpx.MockTransport`-backed client.

---

## Frontend

### React + TypeScript
The user-facing app. Built via Vite 8 + create-vite (modern flat ESLint + split tsconfig layout).

### Vite — build tool and dev server
**Choice:** Vite.
**Why:** Fast HMR, minimal config, the right fit for a SPA where we control routing and serving (no SSR required for our use case).
**Alternative considered:** Next.js — overkill given no SSR requirement.

### Tailwind CSS v4 — styling
Utility-first CSS via the `@tailwindcss/vite` plugin. CSS-first configuration — no `tailwind.config.ts` file; theme tokens live in `src/index.css` under an `@theme inline` block.

`index.css` carries the **Castline design system**: the 8 brand swatches + support palette as namespaced `--cl-*` tokens (oklch, with the source hex in a comment), the shadcn semantic vars (`--primary`, `--accent`, etc.) mapped onto them, signature **hard offset-shadow** utilities (`shadow-card` / `shadow-card-sm` / `shadow-press` — 0-blur, unlike Tailwind's soft defaults), literal brand radii, and the `cl-pulse` live-badge animation. There is **no dark mode** (the brand is a single cream page with ink/carbon *bands*, so shadcn's `.dark` block and `dark` variant were removed). Full token map and rationale: [`../DesignSystem/DesignSystemMap.md`](../DesignSystem/DesignSystemMap.md).

### shadcn/ui — component library
**Choice:** shadcn/ui on Radix primitives, initialized with a neutral base palette via `npx shadcn@latest init` (shadcn 4.8.0).
**Why:** Copy-paste components we own rather than a black-box library; pairs naturally with Tailwind.
Uses the `cn()` helper at `src/lib/utils.ts` (clsx + tailwind-merge) for class composition. Components installed via `npx shadcn@latest add <name>` land in `src/components/ui/`.

### openapi-typescript — type sync with backend
TypeScript types for the API surface are generated from FastAPI's `/openapi.json` via `openapi-typescript` and written to `apps/frontend/src/api/types.ts`. Run via `make gen-api` (which `docker compose exec`s the frontend container to call `npm run gen:api`); regenerate after backend schema changes. No hand-maintained shared types package, no monorepo workspace tooling.
**Alternative considered:** Hand-maintained shared types package — more moving parts, drift risk.
**Note:** Currently installed with `--legacy-peer-deps` in `Dockerfile.dev` because `openapi-typescript@7.x` ships a `peerDep: typescript@^5.x` while the project uses TS 6. The tool works correctly with TS 6 at runtime; the peer-dep constraint is overly conservative. Revisit if a future change makes a more targeted fix (e.g., `overrides` in `package.json`) feasible.

### react-router — routing
**Choice:** `react-router` v7. `App.tsx` mounts `<BrowserRouter>` around `<AppRoutes>` (`src/app-routes.tsx`); the route tree is kept separate from the router so tests can mount it in a `MemoryRouter`. Pages live in `src/pages/` and share a `SiteLayout` (Header + `<Outlet>` + Footer). Routes: `/` (home), `/anglers` (roster), `/anglers/:slug` (profile placeholder, deferred).
Data fetching is currently a small hand-rolled hook (`src/hooks/use-anglers.ts`) over the generated types; a dedicated data-fetching layer (e.g. TanStack Query) is not yet decided.

### Fonts — @fontsource
**Choice:** the three Castline brand faces are self-hosted via Fontsource npm packages — `@fontsource-variable/rethink-sans` (display), `@fontsource-variable/epilogue` (body + ALL-CAPS labels), `@fontsource/bbh-hegarty` (brushy accent, static 400). Imported at the top of `src/index.css`.
**Why:** all three are open (OFL) and on Fontsource, so one consistent mechanism, no licensing blocker, no manual `@font-face`/TTF management. Replaced the starter's Geist.

### lucide-react — icons
**Choice:** `lucide-react` behind a thin `Icon` wrapper (`src/components/ui/icon.tsx`) that bakes in the brand conventions (~2px stroke, `currentColor`, `live` → flame). The wrapper takes the glyph component as a prop so the source can be swapped to a bespoke icon set later without touching call-site ergonomics.

### Vitest + React Testing Library — frontend tests
**Choice:** Vitest (jsdom) + `@testing-library/react` + `@testing-library/jest-dom`, configured in `vite.config.ts` (`test` block) with `src/test/setup.ts`. Tests are colocated as `*.test.ts(x)`; run via `make test-frontend` or `npm run test`.
**Why:** Vite-native test runner (shares the same transform/config), no separate Jest/Babel toolchain.

---

## Infrastructure

### Docker Compose — orchestration
**Choice:** Compose with the **base + override pattern**.
- `docker-compose.yml` defines shared services.
- `docker-compose.override.yml` is auto-loaded in dev (ports, bind mounts, `--reload`).
- `docker-compose.prod.yml` is explicit for prod (`docker compose -f docker-compose.yml -f docker-compose.prod.yml ...`).

### PostgreSQL 16-alpine
Official image, configured via env vars (loaded from `.env` via `env_file:`) and bind-mounted `infra/postgres/init/` for first-run init scripts. Dev data lives at `./data/postgres/` (gitignored, bind-mounted into the container at `/var/lib/postgresql/data`). Healthcheck via `pg_isready`; the backend `depends_on` postgres with `condition: service_healthy` so it won't start until the database is ready.

### MediaMTX — stream ingest + packager host
Custom image (`infra/mediamtx/Dockerfile`) pinned to `bluenviron/mediamtx:1.19.1-ffmpeg` (Alpine-based, ships ffmpeg) plus `curl`/`jq` for the hook scripts. Configured via `infra/mediamtx/mediamtx.yml`. Accepts SRT publishes on UDP 8890, where **the MediaMTX path is the angler's stream key** (`streamid=publish:<key>`).

- **Publish auth ("reject at the door").** `authMethod: http` — MediaMTX asks the backend (`/api/internal/mediamtx/auth`) before accepting any publish; unknown or revoked keys are refused at the SRT handshake and never touch disk. The callback URL carries the shared `MEDIAMTX_WEBHOOK_SECRET` and is injected via the `MTX_AUTHHTTPADDRESS` env var in compose, keeping the secret out of the committed config.
- **HLS packaging.** MediaMTX's own HLS muxer is **off**. `runOnReady` runs `scripts/on-ready.sh`: it registers the stream with the backend (creating the `Stream` row), then `exec`s an ffmpeg packager that remuxes the loopback RTSP feed (`-c copy`, no transcode, ~2–5% CPU) into **event-style fmp4 HLS** at `/recordings/<stream id>/` — 4s append-only segments, so viewers can scrub back to the very start of a live stream. When the publish stops, MediaMTX SIGINTs the packager; ffmpeg finalizes the playlist with `#EXT-X-ENDLIST` and the same files become the VOD. The accepted tradeoff: ~15–20s live latency for one player/one protocol. Publishers must send **H.264 + AAC** (pure remux — no HEVC).
- **Stream end.** `runOnNotReady` runs `scripts/on-not-ready.sh`: backstops the `#EXT-X-ENDLIST` if ffmpeg died ungracefully, then tells the backend to mark the stream `ended`.
- RTSP is loopback-only (`127.0.0.1:8554`, the packager's pull — never published); RTMP / WebRTC / MoQ are disabled. Stats API at port 9997 (dev only).

### Nginx — production edge
Custom multi-stage `Dockerfile` at `infra/nginx/Dockerfile`. Stage 1 (`node:22-alpine` builder) runs `npm ci --legacy-peer-deps` and `npm run build` against `apps/frontend/`; stage 2 (`nginx:alpine`) removes the stock `default.conf`, copies in `infra/nginx/nginx.conf` + `infra/nginx/conf.d/fishingreels.conf`, and copies the built `dist/` into `/usr/share/nginx/html`. Produces a single immutable image that serves the SPA at `/`, proxies `/api/*` to the FastAPI service via `upstream backend { server backend:8000; }` (compose DNS), and serves HLS at `/streams/*` from a read-only bind mount of `./data/hls/` at `/var/streams/`.

**HLS URLs are routed by file extension**: only `*.m3u8|m4s|mp4|ts` under `/streams/` is media — extension-less `/streams` and `/streams/<id>` are SPA page routes and fall through to `index.html`. Header policy: playlists are `Cache-Control: no-cache` (an event playlist grows while live); segments are `immutable` (an event playlist never rewrites one). The dev `hls` service (`infra/nginx/dev-hls.conf`) applies the same policy.

The build context is the repo root (`.` in `docker-compose.prod.yml`) so the builder stage can reach `apps/frontend/` and the final stage can reach `infra/nginx/`. A repo-root `.dockerignore` excludes `node_modules/`, `data/`, `.venv/`, `.env*`, etc. to keep the build context small.

In dev, the edge nginx is **not** in the stack — Vite is the edge, proxying `/api/*` to the backend and `/streams/*.{m3u8,m4s,mp4,ts}` to a minimal `hls` nginx service (`nginx:1.27-alpine` + `infra/nginx/dev-hls.conf`, dev override only) that serves `./data/hls` read-only on port 8888. The prod stack is opt-in via `make prod-up` (which runs `docker compose -f docker-compose.yml -f docker-compose.prod.yml up -d --build`); the dev `docker-compose.override.yml` is not auto-loaded when explicit `-f` flags are passed, so backend/postgres host ports are absent in prod and only nginx (`:80`) and MediaMTX SRT (`:8890/udp`) are publicly exposed.

**Currently HTTP-only on port 80.** TLS / HTTPS is a future deployment concern (cert source, renewal, prod hostname).

---

## Developer workflow

### Make — task runner
`FishingReels/Makefile` is the user-facing entry point for everyday dev commands. `make up`, `make down`, `make logs`, `make migrate`, `make test`, `make shell-backend`, `make shell-db`, `make clean`, etc. — see `FishingReels/README.md` for the full table. Make is a thin wrapper over `docker compose` so commands stay short and consistent across the team instead of "what was the exact compose invocation again?"

---

## Conventions

### API URL prefix
FastAPI routes are mounted under `/api` (`app.include_router(router, prefix="/api")`). Both the Vite dev proxy and the nginx prod proxy forward `/api/*` to the backend **without path rewriting**, so URLs match across dev and prod.

### Repo and git
- Single git repository covering the whole vault (notes + code).
- `Work/`, `.obsidian/`, and the original `FishingReels Project.md` brain-dump are gitignored.
- `Docs/` and `FishingReels/` are tracked.
- Commits are author-only — no `Co-Authored-By` trailers.
