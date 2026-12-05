import type { Angler, Me, Stream, YouTubeIntegration } from "@/api/client"

let seq = 0

// Builds a valid Angler with unique id/slug; override any field per test.
export function makeAngler(overrides: Partial<Angler> = {}): Angler {
  seq += 1
  return {
    id: `id-${seq}`,
    display_name: `Angler ${seq}`,
    slug: `angler-${seq}`,
    bio: null,
    avatar_url: null,
    status: "active",
    home_state: "FL",
    home_town: "Tampa",
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    ...overrides,
  }
}

// Builds a valid Stream (live by default) with a unique id; override per test.
export function makeStream(overrides: Partial<Stream> = {}): Stream {
  seq += 1
  return {
    id: `stream-${seq}`,
    status: "live",
    started_at: "2026-06-01T15:00:00Z",
    ended_at: null,
    playlist_url: `/streams/stream-${seq}/index.m3u8`,
    angler: {
      id: `id-${seq}`,
      display_name: `Angler ${seq}`,
      slug: `angler-${seq}`,
      avatar_url: null,
    },
    created_at: "2026-06-01T15:00:00Z",
    updated_at: "2026-06-01T15:00:00Z",
    ...overrides,
  }
}

// Builds a signed-in /api/auth/me payload; pass angler: null for a user who
// hasn't got a profile.
export function makeMe(overrides: Partial<Me> = {}): Me {
  seq += 1
  return {
    user: {
      id: `user-${seq}`,
      email: `user${seq}@example.com`,
      display_name: `User ${seq}`,
      avatar_url: null,
      user_type: "angler",
    },
    angler: makeAngler(),
    ...overrides,
  }
}

// Builds a connected /api/integrations/youtube payload; override per test
// (e.g. status: "not_connected", channel: null).
export function makeYouTubeIntegration(
  overrides: Partial<YouTubeIntegration> = {},
): YouTubeIntegration {
  seq += 1
  return {
    status: "connected",
    google_email: `channel${seq}@example.com`,
    channel: {
      youtube_channel_id: `UC-${seq}`,
      title: `Channel ${seq}`,
      thumbnail_url: null,
      live_enabled: true,
      live_checked_at: "2026-12-01T12:00:00Z",
    },
    ...overrides,
  }
}
