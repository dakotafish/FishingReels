import { useEffect, useState } from "react"
import { useLocation, useSearchParams } from "react-router"

import {
  AUTH_ERRORS,
  YOUTUBE_CONNECTED,
  YOUTUBE_ERRORS,
  messageFor,
} from "@/lib/oauth-messages"

export type UrlNotice = { variant: "success" | "error"; message: string }

// The params OAuth callbacks redirect back with, and what each one means.
const RULES: { param: string; toNotice: (value: string) => UrlNotice | null }[] = [
  { param: "auth_error", toNotice: (v) => ({ variant: "error", message: messageFor(AUTH_ERRORS, v) }) },
  { param: "youtube_error", toNotice: (v) => ({ variant: "error", message: messageFor(YOUTUBE_ERRORS, v) }) },
  {
    param: "youtube",
    toNotice: (v) => (v === "connected" ? { variant: "success", message: YOUTUBE_CONNECTED } : null),
  },
]

export function noticeFromParams(params: URLSearchParams): UrlNotice | null {
  for (const { param, toNotice } of RULES) {
    const value = params.get(param)
    const notice = value ? toNotice(value) : null
    if (notice) return notice
  }
  return null
}

/**
 * Turns an OAuth callback's result params (`?auth_error=`, `?youtube_error=`,
 * `?youtube=connected`) into a one-off notice, then strips them from the URL
 * (replace, not push) so a refresh or the back button doesn't repeat it — and
 * so they never leak into a later sign-in's `next`. Mounted once, in SiteLayout.
 * The notice belongs to the page it arrived on and clears on navigation.
 */
export function useUrlNotice(): { notice: UrlNotice | null; dismiss: () => void } {
  const [searchParams, setSearchParams] = useSearchParams()
  const { pathname } = useLocation()
  const [shown, setShown] = useState<{ notice: UrlNotice; path: string } | null>(null)

  // Adjusting state while rendering (React's alternative to a sync effect).
  const fromUrl = noticeFromParams(searchParams)
  if (fromUrl && (shown?.path !== pathname || shown.notice.message !== fromUrl.message)) {
    setShown({ notice: fromUrl, path: pathname })
  } else if (!fromUrl && shown && shown.path !== pathname) {
    setShown(null)
  }

  const hasParams = RULES.some(({ param }) => searchParams.has(param))
  useEffect(() => {
    if (!hasParams) return
    setSearchParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        RULES.forEach(({ param }) => next.delete(param))
        return next
      },
      { replace: true },
    )
  }, [hasParams, setSearchParams])

  return { notice: shown?.notice ?? null, dismiss: () => setShown(null) }
}
