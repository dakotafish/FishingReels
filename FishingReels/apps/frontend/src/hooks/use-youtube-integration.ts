import { useCallback, useEffect, useState } from "react"

import { ApiError, fetchApi, sendApi, type YouTubeIntegration } from "@/api/client"

const PATH = "/integrations/youtube"

/** Which action is in flight, if any. */
export type Pending = "check" | "disconnect" | null

type Load = { data: YouTubeIntegration | null; loading: boolean; error: string | null }

const LOADING: Load = { data: null, loading: true, error: null }
const IDLE: Load = { data: null, loading: false, error: null }

const ACTION_ERRORS: Record<Exclude<Pending, null>, string> = {
  check: "Couldn’t check live streaming. Try again.",
  disconnect: "Couldn’t disconnect. Try again.",
}

async function fetchIntegration(): Promise<Load> {
  try {
    return { data: await fetchApi<YouTubeIntegration>(PATH), loading: false, error: null }
  } catch (e: unknown) {
    return { data: null, loading: false, error: String(e) }
  }
}

type YouTubeIntegrationState = Load & {
  pending: Pending
  /** The last action's failure, cleared when the next one starts. */
  actionError: string | null
  checkLive: () => Promise<void>
  disconnect: () => Promise<void>
}

/**
 * The signed-in user's YouTube connection, plus its actions. Pass
 * `enabled: false` (anonymous, or no angler profile) to skip the request.
 * Connecting isn't here: it's a full-page navigation to /connect.
 */
export function useYouTubeIntegration(enabled: boolean): YouTubeIntegrationState {
  const [load, setLoad] = useState<Load>(LOADING)
  const [pending, setPending] = useState<Pending>(null)
  const [actionError, setActionError] = useState<string | null>(null)

  useEffect(() => {
    if (!enabled) return
    let cancelled = false
    void fetchIntegration().then((next) => {
      if (!cancelled) setLoad(next)
    })
    return () => {
      cancelled = true
    }
  }, [enabled])

  const reload = useCallback(async () => setLoad(await fetchIntegration()), [])

  const run = useCallback(
    async (kind: Exclude<Pending, null>, action: () => Promise<void>) => {
      setPending(kind)
      setActionError(null)
      try {
        await action()
      } catch (e: unknown) {
        // 409: the grant died since the page loaded (e.g. Google revoked
        // it) — reload so the card shows the reconnect state.
        if (e instanceof ApiError && e.status === 409) await reload()
        else setActionError(ACTION_ERRORS[kind])
      } finally {
        setPending(null)
      }
    },
    [reload],
  )

  const checkLive = useCallback(
    () =>
      run("check", async () => {
        const data = await sendApi<YouTubeIntegration>(`${PATH}/live-check`, { method: "POST" })
        setLoad({ data, loading: false, error: null })
      }),
    [run],
  )

  const disconnect = useCallback(
    () =>
      run("disconnect", async () => {
        await sendApi(PATH, { method: "DELETE" })
        await reload()
      }),
    [run, reload],
  )

  return { ...(enabled ? load : IDLE), pending, actionError, checkLive, disconnect }
}
