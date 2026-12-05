import { afterEach, describe, expect, it, vi } from "vitest"

import { ApiError, fetchApi, sendApi } from "./client"

afterEach(() => vi.unstubAllGlobals())

function stubFetch(response: { ok: boolean; status: number; json?: () => Promise<unknown> }) {
  const fetchMock = vi.fn().mockResolvedValue(response)
  vi.stubGlobal("fetch", fetchMock)
  return fetchMock
}

describe("fetchApi", () => {
  it("throws an ApiError carrying the status", async () => {
    stubFetch({ ok: false, status: 404 })
    const err = await fetchApi("/x").catch((e: unknown) => e)
    expect(err).toBeInstanceOf(ApiError)
    expect((err as ApiError).status).toBe(404)
  })
})

describe("sendApi", () => {
  it("sends the method and JSON body and returns the parsed response", async () => {
    const fetchMock = stubFetch({ ok: true, status: 200, json: async () => ({ ok: 1 }) })
    expect(await sendApi("/thing", { method: "POST", body: { a: 1 } })).toEqual({ ok: 1 })
    expect(fetchMock).toHaveBeenCalledWith("/api/thing", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ a: 1 }),
    })
  })

  it("resolves undefined for 204 without reading a body", async () => {
    const json = vi.fn()
    const fetchMock = stubFetch({ ok: true, status: 204, json })
    expect(await sendApi("/thing", { method: "DELETE" })).toBeUndefined()
    expect(json).not.toHaveBeenCalled()
    expect(fetchMock).toHaveBeenCalledWith("/api/thing", { method: "DELETE" })
  })

  it("throws an ApiError on failure", async () => {
    stubFetch({ ok: false, status: 409 })
    await expect(sendApi("/thing", { method: "POST" })).rejects.toMatchObject({ status: 409 })
  })
})
