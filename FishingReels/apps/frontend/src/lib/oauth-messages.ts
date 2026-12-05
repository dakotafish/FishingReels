// Copy for the codes OAuth callbacks put in the URL. The codes are a contract
// with the backend (auth: app/api/routes/auth.py; YouTube:
// app/services/youtube_errors.py) — add new ones on both sides together.
// Unknown codes fall back to the generic "failed" message; raw codes are never
// shown.

export const AUTH_ERRORS: Record<string, string> = {
  cancelled: "Sign-in was cancelled.",
  invalid_request: "That sign-in attempt expired. Please try again.",
  failed: "Sign-in failed. Please try again.",
}

export const YOUTUBE_ERRORS: Record<string, string> = {
  cancelled: "YouTube connection was cancelled.",
  invalid_request: "That connection attempt expired. Please try again.",
  failed: "Something went wrong connecting YouTube. Please try again.",
  no_angler: "You need an angler profile before you can connect YouTube.",
  no_refresh_token:
    "Google didn’t grant ongoing access. Remove Castline at myaccount.google.com/permissions, then connect again.",
  missing_scope:
    "Castline needs permission to manage your YouTube live streams. Connect again and allow it on Google’s consent screen.",
  no_channel:
    "That Google account has no YouTube channel. Create one on YouTube, or connect a different account.",
  channel_in_use: "That YouTube channel is already connected to another Castline account.",
}

export const YOUTUBE_CONNECTED = "YouTube connected."

export function messageFor(messages: Record<string, string>, code: string): string {
  return messages[code] ?? messages.failed
}
