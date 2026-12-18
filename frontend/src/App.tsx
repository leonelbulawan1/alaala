import { lazy, Suspense } from 'react'
import { Link, Route, Routes } from 'react-router-dom'
import { RequireRole } from './layouts/AppLayout'
import Landing from './pages/Landing'
import { AcceptInvite, Register, SignIn } from './pages/Auth'
import { Disclaimer, Spinner } from './components/common/ui'
import { Logo } from './components/common/Logo'
import { ServerStatus } from './components/common/ServerStatus'

const Dashboard = lazy(() => import('./pages/owner/Dashboard'))
const Diary = lazy(() => import('./pages/owner/Diary'))
const EntryEditor = lazy(() => import('./pages/owner/EntryEditor'))
const EntryDetail = lazy(() => import('./pages/owner/EntryDetail'))
const WritingModes = lazy(() => import('./pages/owner/WritingModes'))
const Beneficiaries = lazy(() => import('./pages/owner/Beneficiaries'))
const AccessMap = lazy(() => import('./pages/owner/AccessMap'))
const Policy = lazy(() => import('./pages/owner/Policy'))
const Vault = lazy(() => import('./pages/owner/Vault'))
const Settings = lazy(() => import('./pages/owner/Settings'))
const PortalHome = lazy(() => import('./pages/portal/Portal').then((m) => ({ default: m.PortalHome })))
const Assistant = lazy(() => import('./pages/portal/Portal').then((m) => ({ default: m.Assistant })))
const Memories = lazy(() => import('./pages/portal/Portal').then((m) => ({ default: m.Memories })))
const Account = lazy(() => import('./pages/portal/Portal').then((m) => ({ default: m.Account })))
const Letters = lazy(() => import('./pages/portal/Portal').then((m) => ({ default: m.Letters })))
const Simulation = lazy(() => import('./pages/admin/Simulation'))

function Legal() {
  return (
    <div className="min-h-dvh bg-paper">
      <header className="mx-auto flex h-16 max-w-3xl items-center px-4"><Logo /></header>
      <main className="mx-auto max-w-3xl px-4 py-10">
        <p className="eyebrow">Legal disclaimer</p>
        <h1 className="display mt-2 text-[34px]">Please read</h1>
        <div className="card mt-6 p-6 text-[15.5px] leading-relaxed space-y-4">
          <p className="font-medium">Letter of Wishes is a personal message and is not a legally valid will or legal document. MMK – Maalaala Mo Kaya is an academic software project and does not provide legal advice.</p>
          <p className="text-muted">Recording a death in MMK is an administrative action inside this application. It is not proof of death and has no legal effect. The AI assistant communicates recorded memories under the owner’s instructions; it does not imitate or speak for any person.</p>
          <p className="text-muted">Use fictional data only when demonstrating this project.</p>
        </div>
        <Link to="/" className="mt-6 inline-block text-wine-700 underline underline-offset-2">Back to MMK</Link>
      </main>
    </div>
  )
}

function NotFound() {
  return (
    <div className="min-h-dvh grid place-items-center px-4 text-center">
      <div>
        <p className="eyebrow">404</p>
        <h1 className="display mt-2 text-[32px]">This page doesn’t exist</h1>
        <Link to="/" className="mt-4 inline-block text-wine-700 underline underline-offset-2">Go home</Link>
        <div className="mt-10 max-w-md"><Disclaimer compact /></div>
      </div>
    </div>
  )
}

export default function App() {
  return (
    <Suspense fallback={<Spinner />}>
      <ServerStatus />
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/signin" element={<SignIn />} />
        <Route path="/invite/:token" element={<AcceptInvite />} />
        <Route path="/register" element={<Register />} />
        <Route path="/legal" element={<Legal />} />
        <Route path="/app" element={<RequireRole role="owner" />}>
          <Route index element={<Dashboard />} />
          <Route path="diary" element={<Diary />} />
          <Route path="diary/new" element={<EntryEditor />} />
          <Route path="diary/:id" element={<EntryDetail />} />
          <Route path="writing-modes" element={<WritingModes />} />
          <Route path="beneficiaries" element={<Beneficiaries />} />
          <Route path="policy" element={<Policy />} />
          <Route path="access-map" element={<AccessMap />} />
          <Route path="vault" element={<Vault />} />
          <Route path="settings" element={<Settings />} />
        </Route>
        <Route path="/portal" element={<RequireRole role="beneficiary" />}>
          <Route index element={<PortalHome />} />
          <Route path="assistant" element={<Assistant />} />
          <Route path="memories" element={<Memories />} />
          <Route path="letters" element={<Letters />} />
          <Route path="account" element={<Account />} />
        </Route>
        <Route path="/admin" element={<RequireRole role="admin" />}>
          <Route index element={<Simulation />} />
        </Route>
        <Route path="*" element={<NotFound />} />
      </Routes>
    </Suspense>
  )
}
