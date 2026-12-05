import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react"

import type { Me } from "@/api/client"
import { AuthContext } from "@/hooks/use-auth"

function isMe(body: unknown): body is Me {
  const user = (body as { user?: { id?: unknown } } | null)?.user
  return typeof user?.id === "string"
}

// Loads the session once from GET /api/auth/me. The session itself lives in an
// HttpOnly cookie — the browser never handles a token. 401 means anonymous;
// any other failure is treated the same (the site works logged-out).
function AuthProvider({ children }: { children: ReactNode }) {
  const [me, setMe] = useState<Me | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let cancelled = false
    fetch("/api/auth/me")
      .then(async (res) => {
        if (!res.ok) return null
        const body: unknown = await res.json()
        return isMe(body) ? body : null
      })
      .catch(() => null)
      .then((result) => {
        if (cancelled) return
        setMe(result)
        setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [])

  const signOut = useCallback(async () => {
    await fetch("/api/auth/logout", { method: "POST" }).catch(() => {})
    setMe(null)
  }, [])

  const value = useMemo(() => ({ me, loading, signOut }), [me, loading, signOut])
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

export { AuthProvider }
