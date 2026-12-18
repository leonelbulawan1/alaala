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
    super(body?.error?.message ?? (status === 0 ? 'Cannot reach the Alaala server. If it was idle it can take up to a minute to wake up — please try again.' : 'Something went wrong.'))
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

export async function api<T>(path: string, options: { method?: string; body?: unknown } = {}): Promise<T> {
  const session = sessionStore.load()
  const headers: Record<string, string> = { 'Content-Type': 'application/json' }
  if (session?.token) headers.Authorization = `Bearer ${session.token}`
  let res: Response
  try {
    res = await fetch(`${BASE}${path}`, {
      method: options.method ?? 'GET',
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
    })
  } catch {
    throw new ApiError(0, null)
  }
  if (res.status === 401 && session && !path.startsWith('/api/auth/login')) onUnauthorized?.()
  const text = await res.text()
  const data = text ? JSON.parse(text) : null
  if (!res.ok) throw new ApiError(res.status, data as ApiErrorBody)
  return data as T
}

export const get = <T,>(path: string) => api<T>(path)
export const post = <T,>(path: string, body?: unknown) => api<T>(path, { method: 'POST', body: body ?? {} })
export const put = <T,>(path: string, body?: unknown) => api<T>(path, { method: 'PUT', body: body ?? {} })
export const patch = <T,>(path: string, body?: unknown) => api<T>(path, { method: 'PATCH', body: body ?? {} })
