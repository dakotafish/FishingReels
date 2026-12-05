import type { components, paths } from '@/api/types'

const API_BASE = '/api'

/** A non-2xx API response. `status` lets callers tell e.g. a 409 from a 500. */
export class ApiError extends Error {
  readonly status: number
  readonly path: string

  constructor(status: number, path: string) {
    super(`API ${path} failed: ${status}`)
    this.name = 'ApiError'
    this.status = status
    this.path = path
  }
}

export async function fetchApi<T>(path: string): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`)
  if (!response.ok) throw new ApiError(response.status, path)
  return response.json() as Promise<T>
}

/** A mutating request. Resolves to the JSON body, or undefined for a 204. */
export async function sendApi<T = void>(
  path: string,
  init: { method: 'POST' | 'PUT' | 'PATCH' | 'DELETE'; body?: unknown },
): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    method: init.method,
    ...(init.body === undefined
      ? {}
      : { headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(init.body) }),
  })
  if (!response.ok) throw new ApiError(response.status, path)
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}

export type HealthResponse =
  paths['/api/health']['get']['responses']['200']['content']['application/json']

export type Angler = components['schemas']['AnglerRead']

export type Stream = components['schemas']['StreamRead']

// GET /api/auth/me — the signed-in user plus their claimed angler (or null).
export type Me = components['schemas']['MeRead']

// GET /api/integrations/youtube — the user's YouTube connection (never tokens).
export type YouTubeIntegration = components['schemas']['YouTubeIntegrationRead']
export type YouTubeChannel = components['schemas']['YouTubeChannelRead']
