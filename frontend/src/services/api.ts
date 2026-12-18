import type { ApiErrorBody, Session } from '../types/api'

const BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, '') ?? 'http://localhost:8000'
const STORAGE_KEY = 'alaala.session'

export class ApiError extends Error {
  status: number
  code: string
  line: number | null
  column: number | null
  fields: { field: string; message: string }[]

  constructor(status: number, body: ApiErrorBody | null) {
    super(body?.error?.message ?? (status === 0 ? 'Cannot reach the MMK server. If it was idle it can take up to a minute to wake up — please try again.'
      : status >= 500 ? 'The server had a problem. Please try again in a moment.' : 'Something went wrong.'))
    this.status = status
    this.code = body?.error?.code ?? 'unknown'
    this.line = body?.error?.location?.line ?? null
    this.column = body?.error?.location?.column ?? null
    this.fields = body?.error?.fields ?? []
  }
}

// The token lives in sessionStorage: it is cleared when the tab closes.
export const sessionStore = {
  load(): Session | null {
    try {
      const raw = sessionStorage.getItem(STORAGE_KEY)
      return raw ? (JSON.parse(raw) as Session) : null
    } catch {
      return null
    }
  },
  save(s: Session | null) {
    try {
      if (s) sessionStorage.setItem(STORAGE_KEY, JSON.stringify(s))
      else sessionStorage.removeItem(STORAGE_KEY)
    } catch {
      /* storage unavailable: session lasts for this page only */
    }
  },
}

let onUnauthorized: (() => void) | null = null
export function setUnauthorizedHandler(fn: (() => void) | null) {
  onUnauthorized = fn
}

const RETRYABLE = new Set([502, 503, 504])
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms))

function parse(text: string): unknown {
  try { return text ? JSON.parse(text) : null } catch { return null } // e.g. a hosting proxy's HTML error page
}

/**
 * Fetch with a timeout. Safe (GET) requests are retried while a sleeping free-tier
 * server wakes up (network error or 502/503/504), so the first visit does not just fail.
 */
export async function api<T>(path: string, options: { method?: string; body?: unknown; timeoutMs?: number } = {}): Promise<T> {
  const method = options.method ?? 'GET'
  const attempts = method === 'GET' ? 3 : 1
  for (let attempt = 1; ; attempt++) {
    const session = sessionStore.load()
    const headers: Record<string, string> = { 'Content-Type': 'application/json' }
    if (session?.token) headers.Authorization = `Bearer ${session.token}`
    const ctrl = new AbortController()
    const timer = setTimeout(() => ctrl.abort(), options.timeoutMs ?? 45_000)
    let res: Response | null = null
    try {
      res = await fetch(`${BASE}${path}`, {
        method, headers, signal: ctrl.signal,
        body: options.body === undefined ? undefined : JSON.stringify(options.body),
      })
    } catch {
      res = null
    } finally {
      clearTimeout(timer)
    }
    if ((!res || RETRYABLE.has(res.status)) && attempt < attempts) {
      await sleep(attempt * 2000)
      continue
    }
    if (!res) throw new ApiError(0, null)
    if (res.status === 401 && session && !path.startsWith('/api/auth/login')) onUnauthorized?.()
    const data = parse(await res.text())
    if (!res.ok) throw new ApiError(res.status, data as ApiErrorBody)
    return data as T
  }
}

export const get = <T,>(path: string) => api<T>(path)
export const post = <T,>(path: string, body?: unknown, timeoutMs?: number) => api<T>(path, { method: 'POST', body: body ?? {}, timeoutMs })
export const put = <T,>(path: string, body?: unknown) => api<T>(path, { method: 'PUT', body: body ?? {} })
export const patch = <T,>(path: string, body?: unknown) => api<T>(path, { method: 'PATCH', body: body ?? {} })
