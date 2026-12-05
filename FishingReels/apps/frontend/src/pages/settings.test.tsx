import { beforeEach, describe, expect, it, vi } from "vitest"
import { render, screen } from "@testing-library/react"

import { SettingsPage } from "./settings"
import { AuthContext } from "@/hooks/use-auth"
import { makeMe, makeYouTubeIntegration } from "@/test/fixtures"
import type { Me } from "@/api/client"

const mockUseYouTube = vi.fn()
vi.mock("@/hooks/use-youtube-integration", () => ({
  useYouTubeIntegration: (enabled: boolean) => mockUseYouTube(enabled),
}))

const idle = { pending: null, actionError: null, checkLive: vi.fn(), disconnect: vi.fn() }

beforeEach(() => {
  mockUseYouTube.mockReset()
  mockUseYouTube.mockReturnValue({ data: makeYouTubeIntegration(), loading: false, error: null, ...idle })
})

function renderAs(me: Me | null, loading = false) {
  return render(
    <AuthContext.Provider value={{ me, loading, signOut: async () => {} }}>
      <SettingsPage />
    </AuthContext.Provider>,
  )
}

describe("SettingsPage", () => {
  it("asks anonymous visitors to sign in, returning to settings", () => {
    renderAs(null)
    expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute(
      "href",
      "/api/auth/google/login?next=%2Fsettings",
    )
    expect(mockUseYouTube).not.toHaveBeenCalled()
  })

  it("explains why users without an angler can't connect", () => {
    renderAs(makeMe({ angler: null }))
    expect(screen.getByText(/needs an angler profile/)).toBeInTheDocument()
    expect(screen.queryByRole("link", { name: "Connect YouTube" })).not.toBeInTheDocument()
    expect(mockUseYouTube).toHaveBeenCalledWith(false)
  })

  it("shows the YouTube card for an angler", () => {
    const data = makeYouTubeIntegration()
    mockUseYouTube.mockReturnValue({ data, loading: false, error: null, ...idle })
    renderAs(makeMe())
    expect(mockUseYouTube).toHaveBeenCalledWith(true)
    expect(screen.getByText(data.channel!.title)).toBeInTheDocument()
  })

  it("shows loading and error states", () => {
    mockUseYouTube.mockReturnValue({ data: null, loading: true, error: null, ...idle })
    const { unmount } = renderAs(makeMe())
    expect(screen.getByText("Loading…")).toBeInTheDocument()
    unmount()

    mockUseYouTube.mockReturnValue({ data: null, loading: false, error: "boom", ...idle })
    renderAs(makeMe())
    expect(screen.getByText(/Couldn’t load your YouTube connection/)).toBeInTheDocument()
  })
})
