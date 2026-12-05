import { describe, expect, it, vi } from "vitest"
import { fireEvent, render, screen } from "@testing-library/react"

import { Notice } from "./notice"

describe("Notice", () => {
  it("announces errors assertively and others politely", () => {
    const { rerender } = render(<Notice variant="error">Broken</Notice>)
    expect(screen.getByRole("alert")).toHaveTextContent("Broken")

    rerender(<Notice variant="success">Done</Notice>)
    expect(screen.getByRole("status")).toHaveTextContent("Done")
    expect(screen.queryByRole("alert")).not.toBeInTheDocument()
  })

  it("shows a dismiss button only when dismissable", () => {
    const onDismiss = vi.fn()
    const { rerender } = render(<Notice>Hi</Notice>)
    expect(screen.queryByRole("button", { name: "Dismiss" })).not.toBeInTheDocument()

    rerender(<Notice onDismiss={onDismiss}>Hi</Notice>)
    fireEvent.click(screen.getByRole("button", { name: "Dismiss" }))
    expect(onDismiss).toHaveBeenCalled()
  })
})
