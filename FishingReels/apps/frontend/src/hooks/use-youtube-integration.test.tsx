import { afterEach, describe, expect, it, vi } from "vitest"
import { act, renderHook, waitFor } from "@testing-library/react"

import { useYouTubeIntegration } from "./use-youtube-integration"
import { makeYouTubeIntegration } from "@/test/fixtures"

afterEach(() => vi.unstubAllGlobals())

function ok(body: unknown, status = 200) {
  return { ok: true, status, json: async () => body }
}

describe("useYouTubeIntegration", () => {
  it("loads the connection", async () => {
    const data = makeYouTubeIntegration()
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(ok(data)))

    const { result } = renderHook(() => useYouTubeIntegration(true))

    await waitFor(() => expect(result.current.loading).toBe(false))
    expect(result.current.data).toEqual(data)
  })

  it("makes no request when disabled", () => {
    const fetchMock = vi.fn()
    vi.stubGlobal("fetch", fetchMock)
    const { result } = renderHook(() => useYouTubeIntegration(false))
    expect(result.current.loading).toBe(false)
    expect(fetchMock).not.toHaveBeenCalled()
  })

  it("checkLive POSTs and replaces the data with the response", async () => {
    const before = makeYouTubeIntegration()
    const after = makeYouTubeIntegration()
    const fetchMock = vi.fn().mockResolvedValueOnce(ok(before)).mockResolvedValueOnce(ok(after))
    vi.stubGlobal("fetch", fetchMock)
    const { result } = renderHook(() => useYouTubeIntegration(true))
    await waitFor(() => expect(result.current.data).toEqual(before))

    await act(() => result.current.checkLive())

    expect(fetchMock).toHaveBeenLastCalledWith("/api/integrations/youtube/live-check", {
      method: "POST",
    })
    expect(result.current.data).toEqual(after)
    expect(result.current.pending).toBeNull()
  })

  it("a 409 from checkLive reloads (the grant died)", async () => {
    const revoked = makeYouTubeIntegration({ status: "revoked" })
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(ok(makeYouTubeIntegration()))
      .mockResolvedValueOnce({ ok: false, status: 409 })
      .mockResolvedValueOnce(ok(revoked))
    vi.stubGlobal("fetch", fetchMock)
    const { result } = renderHook(() => useYouTubeIntegration(true))
    await waitFor(() => expect(result.current.loading).toBe(false))

    await act(() => result.current.checkLive())

    expect(result.current.data?.status).toBe("revoked")
    expect(result.current.actionError).toBeNull()
  })

  it("other failures surface as an action error", async () => {
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(ok(makeYouTubeIntegration()))
      .mockResolvedValueOnce({ ok: false, status: 503 })
    vi.stubGlobal("fetch", fetchMock)
    const { result } = renderHook(() => useYouTubeIntegration(true))
    await waitFor(() => expect(result.current.loading).toBe(false))

    await act(() => result.current.checkLive())

    expect(result.current.actionError).toMatch(/Couldn’t check/)
  })

  it("disconnect DELETEs then reloads", async () => {
    const revoked = makeYouTubeIntegration({ status: "revoked" })
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(ok(makeYouTubeIntegration()))
      .mockResolvedValueOnce({ ok: true, status: 204, json: vi.fn() })
      .mockResolvedValueOnce(ok(revoked))
    vi.stubGlobal("fetch", fetchMock)
    const { result } = renderHook(() => useYouTubeIntegration(true))
    await waitFor(() => expect(result.current.loading).toBe(false))

    await act(() => result.current.disconnect())

    expect(fetchMock).toHaveBeenCalledWith("/api/integrations/youtube", { method: "DELETE" })
    expect(result.current.data).toEqual(revoked)
  })
})
