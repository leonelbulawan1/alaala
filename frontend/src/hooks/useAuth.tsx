import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { post, sessionStore, setUnauthorizedHandler } from '../services/api'
import type { Role, Session } from '../types/api'

interface AuthValue {
  session: Session | null
  signIn: (email: string, password: string) => Promise<Session>
  register: (body: { email: string; password: string; display_name: string; handle: string; pronoun: string }) => Promise<Session>
  signOut: () => void
  adoptToken: (t: { access_token: string; role: Role; display_name: string }) => void
}

const AuthContext = createContext<AuthValue | null>(null)

interface TokenOut { access_token: string; role: Role; display_name: string }

export function AuthProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(() => sessionStore.load())
  const qc = useQueryClient()

  const apply = useCallback((s: Session | null) => {
    sessionStore.save(s)
    setSession(s)
    qc.clear()
  }, [qc])

  useEffect(() => {
    setUnauthorizedHandler(() => apply(null))
    return () => setUnauthorizedHandler(null)
  }, [apply])

  const value = useMemo<AuthValue>(() => ({
    session,
    async signIn(email, password) {
      const t = await post<TokenOut>('/api/auth/login', { email, password })
      const s = { token: t.access_token, role: t.role, displayName: t.display_name }
      apply(s)
      return s
    },
    async register(body) {
      const t = await post<TokenOut>('/api/auth/register', body)
      const s = { token: t.access_token, role: t.role, displayName: t.display_name }
      apply(s)
      return s
    },
    signOut: () => apply(null),
    adoptToken: (t) => { const s = { token: t.access_token, role: t.role, displayName: t.display_name }; sessionStore.save(s); setSession(s) },
  }), [session, apply])

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

// eslint-disable-next-line react-refresh/only-export-components
export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}

export function homeFor(role: Role) {
  return role === 'owner' ? '/app' : role === 'beneficiary' ? '/portal' : '/admin'
}
