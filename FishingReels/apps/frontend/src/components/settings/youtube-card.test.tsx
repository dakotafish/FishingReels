import { describe, expect, it, vi } from "vitest"
import { fireEvent, render, screen } from "@testing-library/react"

import { YOUTUBE_CONNECT_HREF, YouTubeCard } from "./youtube-card"
import { makeYouTubeIntegration } from "@/test/fixtures"
import type { YouTubeIntegration } from "@/api/client"

function renderCard(integration: YouTubeIntegration, props: Partial<Parameters<typeof YouTubeCard>[0]> = {}) {
  const handlers = { onCheckLive: vi.fn(), onDisconnect: vi.fn() }
  render(
    <YouTubeCard integration={integration} pending={null} actionError={null} {...handlers} {...props} />,
  )
  return handlers
}

describe("YouTubeCard", () => {
  it("offers Connect as a full-page link when not connected", () => {
    renderCard(makeYouTubeIntegration({ status: "not_connected", channel: null, google_email: null }))
    expect(screen.getByRole("link", { name: "Connect YouTube" })).toHaveAttribute(
      "href",
      YOUTUBE_CONNECT_HREF,
    )
  })

  it("shows the connected channel and live status", () => {
    const integration = makeYouTubeIntegration()
    renderCard(integration)
    expect(screen.getByText(integration.channel!.title)).toBeInTheDocument()
    expect(screen.getByText(integration.google_email!)).toBeInTheDocument()
    expect(screen.getByText("Live streaming enabled")).toBeInTheDocument()
    expect(screen.queryByText(/up to 24 hours/)).not.toBeInTheDocument()
  })

  it("explains the 24-hour wait when live streaming isn't enabled", () => {
    const integration = makeYouTubeIntegration()
    integration.channel!.live_enabled = false
    renderCard(integration)
    expect(screen.getByText("Live streaming not enabled")).toBeInTheDocument()
    expect(screen.getByText(/up to 24 hours/)).toBeInTheDocument()
  })

  it("Check again calls back and shows progress", () => {
    const { onCheckLive } = renderCard(makeYouTubeIntegration())
    fireEvent.click(screen.getByRole("button", { name: "Check again" }))
    expect(onCheckLive).toHaveBeenCalled()
  })

  it("disables actions while one is pending", () => {
    renderCard(makeYouTubeIntegration(), { pending: "check" })
    expect(screen.getByRole("button", { name: "Checking…" })).toBeDisabled()
    expect(screen.getByRole("button", { name: "Disconnect" })).toBeDisabled()
  })

  it("asks for confirmation before disconnecting", () => {
    const { onDisconnect } = renderCard(makeYouTubeIntegration())

    fireEvent.click(screen.getByRole("button", { name: "Disconnect" }))
    expect(onDisconnect).not.toHaveBeenCalled()
    expect(screen.getByText(/Disconnect YouTube\?/)).toBeInTheDocument()

    fireEvent.click(screen.getByRole("button", { name: "Cancel" }))
    expect(screen.queryByText(/Disconnect YouTube\?/)).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole("button", { name: "Disconnect" }))
    fireEvent.click(screen.getByRole("button", { name: "Disconnect" }))
    expect(onDisconnect).toHaveBeenCalledTimes(1)
  })

  it("offers Reconnect when access was revoked", () => {
    const integration = makeYouTubeIntegration({ status: "revoked" })
    renderCard(integration)
    expect(screen.getByText(integration.channel!.title)).toBeInTheDocument()
    expect(screen.getByRole("link", { name: "Reconnect YouTube" })).toHaveAttribute(
      "href",
      YOUTUBE_CONNECT_HREF,
    )
  })

  it("shows an action error", () => {
    renderCard(makeYouTubeIntegration(), { actionError: "Couldn’t disconnect. Try again." })
    expect(screen.getByRole("alert")).toHaveTextContent("Couldn’t disconnect")
  })
})
