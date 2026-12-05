import { describe, it, expect } from "vitest"
import { renderHook } from "@testing-library/react"

import { signInHref, useAuth } from "./use-auth"

describe("useAuth", () => {
  it("reads as anonymous without a provider", () => {
    const { result } = renderHook(() => useAuth())
    expect(result.current.me).toBeNull()
    expect(result.current.loading).toBe(false)
  })
})

describe("signInHref", () => {
  it("encodes the return path as next", () => {
    expect(signInHref("/anglers/wade?tab=casts")).toBe(
      "/api/auth/google/login?next=%2Fanglers%2Fwade%3Ftab%3Dcasts",
    )
  })
})
