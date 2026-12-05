import { describe, expect, it } from "vitest"
import { act, render, screen } from "@testing-library/react"
import { MemoryRouter, useLocation, useNavigate } from "react-router"

import { noticeFromParams, useUrlNotice } from "./use-url-notice"
import { AUTH_ERRORS, YOUTUBE_CONNECTED, YOUTUBE_ERRORS } from "@/lib/oauth-messages"

function Probe() {
  const { notice, dismiss } = useUrlNotice()
  const location = useLocation()
  const navigate = useNavigate()
  return (
    <>
      <p data-testid="url">{location.pathname + location.search}</p>
      {notice && (
        <p data-testid="notice" data-variant={notice.variant}>
          {notice.message}
        </p>
      )}
      <button onClick={dismiss}>dismiss</button>
      <button onClick={() => navigate("/?auth_error=cancelled")}>go-error</button>
      <button onClick={() => navigate("/anglers")}>go-anglers</button>
    </>
  )
}

function renderAt(url: string) {
  return render(
    <MemoryRouter initialEntries={[url]}>
      <Probe />
    </MemoryRouter>,
  )
}

describe("noticeFromParams", () => {
  it("maps known codes and falls back for unknown ones", () => {
    expect(noticeFromParams(new URLSearchParams("auth_error=cancelled"))).toEqual({
      variant: "error",
      message: AUTH_ERRORS.cancelled,
    })
    expect(noticeFromParams(new URLSearchParams("youtube_error=channel_in_use"))?.message).toBe(
      YOUTUBE_ERRORS.channel_in_use,
    )
    expect(noticeFromParams(new URLSearchParams("youtube_error=wat"))?.message).toBe(
      YOUTUBE_ERRORS.failed,
    )
    expect(noticeFromParams(new URLSearchParams("youtube=connected"))).toEqual({
      variant: "success",
      message: YOUTUBE_CONNECTED,
    })
    expect(noticeFromParams(new URLSearchParams("q=1"))).toBeNull()
  })
})

describe("useUrlNotice", () => {
  it("shows the notice and strips only its own params from the URL", () => {
    renderAt("/settings?youtube_error=no_channel&tab=x")
    expect(screen.getByTestId("notice")).toHaveTextContent(YOUTUBE_ERRORS.no_channel)
    expect(screen.getByTestId("url")).toHaveTextContent("/settings?tab=x")
  })

  it("handles Phase 1 sign-in errors on the home page", () => {
    renderAt("/?auth_error=failed")
    expect(screen.getByTestId("notice")).toHaveAttribute("data-variant", "error")
    expect(screen.getByTestId("notice")).toHaveTextContent(AUTH_ERRORS.failed)
    expect(screen.getByTestId("url")).toHaveTextContent(/^\/$/)
  })

  it("can be dismissed, and clears on navigation", () => {
    renderAt("/settings?youtube=connected")
    expect(screen.getByTestId("notice")).toHaveTextContent(YOUTUBE_CONNECTED)
    act(() => screen.getByText("dismiss").click())
    expect(screen.queryByTestId("notice")).not.toBeInTheDocument()

    act(() => screen.getByText("go-error").click())
    expect(screen.getByTestId("notice")).toHaveTextContent(AUTH_ERRORS.cancelled)
    act(() => screen.getByText("go-anglers").click())
    expect(screen.queryByTestId("notice")).not.toBeInTheDocument()
  })

  it("shows nothing without callback params", () => {
    renderAt("/anglers")
    expect(screen.queryByTestId("notice")).not.toBeInTheDocument()
  })
})
