import { describe, it, expect, vi, afterEach } from "vitest"
import { render, screen, fireEvent, within } from "@testing-library/react"
import userEvent from "@testing-library/user-event"

import { Header } from "./header"

afterEach(() => {
  // guard against a leaked scroll lock between cases
  document.body.style.overflow = ""
})

describe("Header", () => {
  it("renders the desktop nav vocabulary", () => {
    render(<Header />)
    for (const label of ["Anglers", "About"]) {
      expect(screen.getByRole("button", { name: label })).toBeInTheDocument()
    }
  })

  it("shows the LIVE badge only when a stream is live", () => {
    const onNav = vi.fn()
    const { rerender } = render(<Header onNav={onNav} />)
    expect(screen.queryByText("LIVE")).not.toBeInTheDocument()

    rerender(<Header live onNav={onNav} />)
    // one badge in the desktop nav, one pinned next to the hamburger
    const badges = screen.getAllByText("LIVE")
    expect(badges).toHaveLength(2)
    fireEvent.click(badges[0])
    expect(onNav).toHaveBeenCalledWith("live")
  })

  it("marks the active link in brand blue", () => {
    render(<Header active="anglers" />)
    expect(screen.getByRole("button", { name: "Anglers" })).toHaveClass("text-cl-sky")
    expect(screen.getByRole("button", { name: "About" })).toHaveClass(
      "text-cl-near-black",
    )
  })

  it("calls onNav when a nav link is clicked", () => {
    const onNav = vi.fn()
    render(<Header onNav={onNav} />)
    fireEvent.click(screen.getByRole("button", { name: "About" }))
    expect(onNav).toHaveBeenCalledWith("about")
  })

  it("opens the drawer, locks body scroll, and closes it", () => {
    render(<Header live />)
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument()
    expect(document.body.style.overflow).toBe("")

    fireEvent.click(screen.getByRole("button", { name: "Open menu" }))
    const dialog = screen.getByRole("dialog")
    expect(dialog).toBeInTheDocument()
    expect(document.body.style.overflow).toBe("hidden")
    // drawer-only entries are present; live shows the "On Air" badge
    expect(within(dialog).getByRole("button", { name: /Live/ })).toBeInTheDocument()
    expect(within(dialog).getByText("On Air")).toBeInTheDocument()

    fireEvent.click(screen.getByRole("button", { name: "Close menu" }))
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument()
    expect(document.body.style.overflow).toBe("")
  })

  it("navigates and closes the drawer when a drawer link is tapped", () => {
    const onNav = vi.fn()
    render(<Header onNav={onNav} />)
    fireEvent.click(screen.getByRole("button", { name: "Open menu" }))
    const dialog = screen.getByRole("dialog")
    fireEvent.click(within(dialog).getByRole("button", { name: /About/ }))
    expect(onNav).toHaveBeenCalledWith("about")
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument()
  })

  describe("account", () => {
    const account = { id: "u1", display_name: "Wade Fisher", avatar_url: null }

    it("hides sign-in when no href is given (e.g. session still loading)", () => {
      render(<Header />)
      expect(screen.queryByRole("link", { name: "Sign in" })).not.toBeInTheDocument()
      expect(screen.queryByRole("button", { name: "Account menu" })).not.toBeInTheDocument()
    })

    it("shows a real Sign in link when anonymous", () => {
      render(<Header signInHref="/api/auth/google/login?next=%2F" />)
      expect(screen.getByRole("link", { name: "Sign in" })).toHaveAttribute(
        "href",
        "/api/auth/google/login?next=%2F",
      )
    })

    it("opens the avatar menu with My profile and Sign out", async () => {
      const user = userEvent.setup()
      const onProfile = vi.fn()
      const onSignOut = vi.fn()
      render(
        <Header
          account={account}
          signInHref="/x"
          onProfile={onProfile}
          onSignOut={onSignOut}
        />,
      )
      expect(screen.queryByRole("link", { name: "Sign in" })).not.toBeInTheDocument()

      await user.click(screen.getByRole("button", { name: "Account menu" }))
      await user.click(await screen.findByRole("menuitem", { name: "My profile" }))
      expect(onProfile).toHaveBeenCalled()

      await user.click(screen.getByRole("button", { name: "Account menu" }))
      await user.click(await screen.findByRole("menuitem", { name: "Sign out" }))
      expect(onSignOut).toHaveBeenCalled()
    })

    it("omits My profile when the user has no angler", async () => {
      const user = userEvent.setup()
      render(<Header account={account} onSignOut={vi.fn()} />)

      await user.click(screen.getByRole("button", { name: "Account menu" }))
      expect(await screen.findByRole("menuitem", { name: "Sign out" })).toBeInTheDocument()
      expect(screen.queryByRole("menuitem", { name: "My profile" })).not.toBeInTheDocument()
    })

    it("offers sign-in and sign-out in the mobile drawer", () => {
      const onSignOut = vi.fn()
      const { rerender } = render(<Header signInHref="/login" />)
      fireEvent.click(screen.getByRole("button", { name: "Open menu" }))
      const drawer = screen.getByRole("dialog")
      expect(within(drawer).getByRole("link", { name: "Sign in" })).toHaveAttribute("href", "/login")

      rerender(<Header account={account} onSignOut={onSignOut} />)
      fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Sign out" }))
      expect(onSignOut).toHaveBeenCalled()
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument()
    })
  
    it("offers Settings in the avatar menu and the drawer", async () => {
      const user = userEvent.setup()
      const onSettings = vi.fn()
      render(<Header account={account} onSettings={onSettings} onSignOut={vi.fn()} />)

      await user.click(screen.getByRole("button", { name: "Account menu" }))
      await user.click(await screen.findByRole("menuitem", { name: "Settings" }))
      expect(onSettings).toHaveBeenCalledTimes(1)

      fireEvent.click(screen.getByRole("button", { name: "Open menu" }))
      fireEvent.click(within(screen.getByRole("dialog")).getByRole("button", { name: "Settings" }))
      expect(onSettings).toHaveBeenCalledTimes(2)
      expect(screen.queryByRole("dialog")).not.toBeInTheDocument()
    })
  })
})
