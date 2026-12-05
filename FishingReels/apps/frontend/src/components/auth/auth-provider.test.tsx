import { describe, it, expect, vi, afterEach } from "vitest"
import { act, render, screen, waitFor } from "@testing-library/react"

import { useAuth } from "@/hooks/use-auth"
import { makeMe } from "@/test/fixtures"
import { AuthProvider } from "./auth-provider"

function Probe() {
  const { me, loading, signOut } = useAuth()
  return (
    <div>
      <span data-testid="state">{loading ? "loading" : me ? me.user.email : "anonymous"}</span>
      <button onClick={() => void signOut()}>sign out</button>
    </div>
  )
}

function renderWith(fetchImpl: ReturnType<typeof vi.fn>) {
  vi.stubGlobal("fetch", fetchImpl)
  return render(
    <AuthProvider>
      <Probe />
    </AuthProvider>,
  )
}

afterEach(() => {
  vi.unstubAllGlobals()
})

describe("AuthProvider", () => {
  it("loads the signed-in user from /api/auth/me", async () => {
    const me = makeMe()
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => me })
    renderWith(fetchMock)

    expect(screen.getByTestId("state")).toHaveTextContent("loading")
    await waitFor(() => expect(screen.getByTestId("state")).toHaveTextContent(me.user.email))
    expect(fetchMock).toHaveBeenCalledWith("/api/auth/me")
  })

  it("treats 401 as anonymous", async () => {
    renderWith(vi.fn().mockResolvedValue({ ok: false, status: 401, json: async () => ({}) }))
    await waitFor(() => expect(screen.getByTestId("state")).toHaveTextContent("anonymous"))
  })

  it("treats a malformed body as anonymous", async () => {
    renderWith(vi.fn().mockResolvedValue({ ok: true, json: async () => [] }))
    await waitFor(() => expect(screen.getByTestId("state")).toHaveTextContent("anonymous"))
  })

  it("treats a network failure as anonymous", async () => {
    renderWith(vi.fn().mockRejectedValue(new TypeError("offline")))
    await waitFor(() => expect(screen.getByTestId("state")).toHaveTextContent("anonymous"))
  })

  it("signOut posts to /api/auth/logout and clears the user", async () => {
    const me = makeMe()
    const fetchMock = vi.fn().mockResolvedValue({ ok: true, json: async () => me })
    renderWith(fetchMock)
    await waitFor(() => expect(screen.getByTestId("state")).toHaveTextContent(me.user.email))

    await act(async () => screen.getByRole("button", { name: "sign out" }).click())

    expect(fetchMock).toHaveBeenCalledWith("/api/auth/logout", { method: "POST" })
    expect(screen.getByTestId("state")).toHaveTextContent("anonymous")
  })
})
