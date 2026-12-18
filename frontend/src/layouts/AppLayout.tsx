import { useEffect, useState, type ComponentType } from 'react'
import { Navigate, NavLink, Outlet, useLocation } from 'react-router-dom'
import {
  BookOpen, FileCode2, Gauge, KeyRound, LogOut, Mail, Menu, MessageCircleHeart, Settings, ShieldCheck, Sparkles,
  TimerReset, Users, X, Grid3x3 } from 'lucide-react'
import { homeFor, useAuth } from '../hooks/useAuth'
import { Logo } from '../components/common/Logo'
import { Disclaimer } from '../components/common/ui'
import type { Role } from '../types/api'
import { cx } from '../utils/format'

type Item = { to: string; label: string; icon: ComponentType<{ className?: string }>; end?: boolean }

const NAV: Record<Role, Item[]> = {
  owner: [
    { to: '/app', label: 'Dashboard', icon: Gauge, end: true },
    { to: '/app/diary', label: 'Diary', icon: BookOpen },
    { to: '/app/writing-modes', label: 'Writing modes', icon: Sparkles },
    { to: '/app/beneficiaries', label: 'Beneficiaries', icon: Users },
    { to: '/app/policy', label: 'Legacy policy', icon: FileCode2 },
    { to: '/app/access-map', label: 'Access map', icon: Grid3x3 },
    { to: '/app/vault', label: 'Vault & integrity', icon: ShieldCheck },
    { to: '/app/settings', label: 'Settings', icon: Settings },
  ],
  beneficiary: [
    { to: '/portal', label: 'Overview', icon: Gauge, end: true },
    { to: '/portal/assistant', label: 'Diary assistant', icon: MessageCircleHeart },
    { to: '/portal/memories', label: 'Memories', icon: BookOpen },
    { to: '/portal/letters', label: 'Letters', icon: Mail },
    { to: '/portal/account', label: 'Account', icon: Settings },
  ],
  admin: [
    { to: '/admin', label: 'Administration', icon: TimerReset, end: true },
  ],
}

const ROLE_LABEL: Record<Role, string> = { owner: 'Diary owner', beneficiary: 'Beneficiary', admin: 'Administrator' }

export function RequireRole({ role }: { role: Role }) {
  const { session } = useAuth()
  const loc = useLocation()
  if (!session) return <Navigate to={role === 'admin' ? '/signin' : `/signin?as=${role}`} replace state={{ from: loc.pathname }} />
  if (session.role !== role) return <Navigate to={homeFor(session.role)} replace />
  return <AppLayout role={role} />
}

function NavList({ role, onNavigate }: { role: Role; onNavigate?: () => void }) {
  return (
    <nav aria-label="Main" className="flex flex-col gap-0.5">
      {NAV[role].map(({ to, label, icon: Icon, end }) => (
        <NavLink
          key={to}
          to={to}
          end={end}
          onClick={onNavigate}
          className={({ isActive }) => cx(
            'flex items-center gap-3 rounded-lg px-3 h-10 text-[14px] transition-colors',
            isActive ? 'bg-wine-50 text-wine-700 font-medium' : 'text-ink/80 hover:bg-paper hover:text-ink')}
        >
          <Icon className="size-[18px] shrink-0" />
          {label}
        </NavLink>
      ))}
    </nav>
  )
}

function UserBlock({ role }: { role: Role }) {
  const { session, signOut } = useAuth()
  return (
    <div className="border-t border-line pt-4 mt-4">
      <div className="flex items-center gap-3 px-1">
        <div className="grid size-9 place-items-center rounded-full bg-wine-50 text-wine-700 text-sm font-semibold">
          {session?.displayName.slice(0, 1).toUpperCase()}
        </div>
        <div className="min-w-0">
          <p className="text-[13.5px] font-medium truncate">{session?.displayName}</p>
          <p className="text-[12px] text-muted truncate">{ROLE_LABEL[role]}</p>
        </div>
      </div>
      <button onClick={signOut} className="mt-3 flex w-full items-center gap-3 rounded-lg px-3 h-9 text-[13.5px] text-muted hover:bg-paper hover:text-ink">
        <LogOut className="size-4" /> Sign out
      </button>
    </div>
  )
}

export function AppLayout({ role }: { role: Role }) {
  const [open, setOpen] = useState(false)
  const loc = useLocation()
  useEffect(() => setOpen(false), [loc.pathname])
  useEffect(() => {
    if (!open) return
    const onKey = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [open])

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[256px_1fr]">
      {/* desktop sidebar */}
      <aside className="hidden lg:flex flex-col border-r border-line bg-white px-4 py-5 sticky top-0 h-dvh">
        <div className="px-1 mb-6"><Logo to={homeFor(role)} /></div>
        <NavList role={role} />
        <div className="mt-auto">
          <div className="rounded-lg bg-paper border border-line p-3 flex gap-2.5">
            <KeyRound className="size-4 text-wine-600 shrink-0 mt-0.5" />
            <p className="text-[12px] text-muted leading-snug">Every access is decided server-side by the Prolog policy engine.</p>
          </div>
          <UserBlock role={role} />
        </div>
      </aside>

      {/* mobile top bar */}
      <header className="lg:hidden sticky top-0 z-30 flex h-14 items-center justify-between border-b border-line bg-white/95 backdrop-blur px-4">
        <Logo to={homeFor(role)} />
        <button aria-label="Open menu" aria-expanded={open} onClick={() => setOpen(true)} className="grid size-10 place-items-center rounded-lg hover:bg-paper">
          <Menu className="size-5" />
        </button>
      </header>

      {/* mobile drawer */}
      {open && (
        <div className="lg:hidden fixed inset-0 z-40" role="dialog" aria-modal="true" aria-label="Menu">
          <button aria-label="Close menu" className="absolute inset-0 bg-ink/30" onClick={() => setOpen(false)} />
          <div className="absolute inset-y-0 left-0 flex w-[min(300px,85vw)] flex-col bg-white px-4 py-4 shadow-xl">
            <div className="mb-5 flex items-center justify-between px-1">
              <Logo to={homeFor(role)} />
              <button aria-label="Close menu" onClick={() => setOpen(false)} className="grid size-10 place-items-center rounded-lg hover:bg-paper">
                <X className="size-5" />
              </button>
            </div>
            <NavList role={role} onNavigate={() => setOpen(false)} />
            <div className="mt-auto"><UserBlock role={role} /></div>
          </div>
        </div>
      )}

      <div className="min-w-0 flex flex-col">
        <main className="flex-1 w-full max-w-[1160px] mx-auto px-4 sm:px-6 lg:px-10 py-6 sm:py-8">
          <Outlet />
        </main>
        <footer className="border-t border-line px-4 sm:px-6 lg:px-10 py-4">
          <div className="max-w-[1160px] mx-auto"><Disclaimer compact /></div>
        </footer>
      </div>
    </div>
  )
}
