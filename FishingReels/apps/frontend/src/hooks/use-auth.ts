import { createContext, useContext } from "react"

import type { Me } from "@/api/client"

type AuthState = {
  /** The signed-in user, or null when anonymous (or still loading). */
  me: Me | null
  loading: boolean
  signOut: () => Promise<void>
}

// The default reads as "anonymous, done loading", so components rendered
// without an AuthProvider (most unit tests) just see a logged-out site.
export const AuthContext = createContext<AuthState>({
  me: null,
  loading: false,
  signOut: async () => {},
})

export function useAuth(): AuthState {
  return useContext(AuthContext)
}

// Sign-in is a full-page navigation into the Google redirect chain, never a
// fetch. `next` brings the user back to where they started.
export function signInHref(returnTo: string): string {
  return `/api/auth/google/login?next=${encodeURIComponent(returnTo)}`
}
