import { useState } from 'react'
import { Link, Navigate, useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { homeFor, useAuth } from '../hooks/useAuth'
import { Logo } from '../components/common/Logo'
import { Alert, Button, Disclaimer, Field, Input, Select } from '../components/common/ui'
import { ApiError, get, post } from '../services/api'
import { cx } from '../utils/format'

const signInSchema = z.object({
  email: z.string().trim().min(1, 'Enter your email').regex(/^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$/, 'Enter a valid email'),
  password: z.string().min(1, 'Enter your password'),
})
type SignInValues = z.infer<typeof signInSchema>

function AuthShell({ children, title, subtitle }: { children: React.ReactNode; title: string; subtitle: string }) {
  return (
    <div className="min-h-dvh grid lg:grid-cols-[1fr_1fr]">
      <div className="hidden lg:flex flex-col justify-between bg-wine-800 text-white p-12">
        <Link to="/" className="flex items-center gap-2.5"><span className="display text-[22px]">Maalaala Mo Kaya</span></Link>
        <div>
          <p className="display text-[34px] leading-tight max-w-md">“Memories are kept by the people who are trusted with them.”</p>
          <p className="mt-4 text-white/70 text-[14px] max-w-md">Access to every entry is decided by the owner’s written policy and enforced on the server.</p>
        </div>
        <p className="text-[12px] text-white/60 max-w-md">Letter of Wishes is a personal message and is not a legally valid will or legal document. MMK – Maalaala Mo Kaya is an academic software project and does not provide legal advice.</p>
      </div>
      <div className="flex flex-col px-4 sm:px-8">
        <div className="h-16 flex items-center lg:hidden"><Logo /></div>
        <div className="flex-1 flex items-center justify-center py-10">
          <div className="w-full max-w-[400px]">
            <h1 className="display text-[30px]">{title}</h1>
            <p className="mt-1 text-muted">{subtitle}</p>
            <div className="mt-7">{children}</div>
          </div>
        </div>
        <div className="py-5 lg:hidden"><Disclaimer compact /></div>
      </div>
    </div>
  )
}

export function SignIn() {
  const { session, signIn } = useAuth()
  const [params, setParams] = useSearchParams()
  const as = params.get('as') === 'beneficiary' ? 'beneficiary' : 'owner'
  const navigate = useNavigate()
  const loc = useLocation()
  const [error, setError] = useState<string | null>(null)
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<SignInValues>({ resolver: zodResolver(signInSchema) })

  if (session) return <Navigate to={homeFor(session.role)} replace />

  const onSubmit = async (v: SignInValues) => {
    setError(null)
    try {
      const s = await signIn(v.email, v.password)
      const from = (loc.state as { from?: string } | null)?.from
      navigate(from && from.startsWith(homeFor(s.role)) ? from : homeFor(s.role), { replace: true })
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Sign in failed.')
    }
  }

  return (
    <AuthShell title="Welcome back" subtitle={as === 'owner' ? 'Sign in to your diary.' : 'Sign in to the memories shared with you.'}>
      <div role="tablist" aria-label="Account type" className="mb-6 grid grid-cols-2 rounded-lg border border-line bg-white p-1 text-[13.5px]">
        {(['owner', 'beneficiary'] as const).map((k) => (
          <button key={k} role="tab" aria-selected={as === k} onClick={() => setParams({ as: k })}
            className={cx('h-8 rounded-md font-medium transition-colors', as === k ? 'bg-wine-50 text-wine-700' : 'text-muted hover:text-ink')}>
            {k === 'owner' ? 'Diary owner' : 'Beneficiary'}
          </button>
        ))}
      </div>
      <form onSubmit={handleSubmit(onSubmit)} noValidate className="flex flex-col gap-4">
        {error && <Alert tone="bad">{error}</Alert>}
        <Field label="Email" htmlFor="email" error={errors.email?.message}>
          <Input id="email" type="email" autoComplete="username" aria-invalid={!!errors.email} {...register('email')} />
        </Field>
        <Field label="Password" htmlFor="password" error={errors.password?.message}>
          <Input id="password" type="password" autoComplete="current-password" aria-invalid={!!errors.password} {...register('password')} />
        </Field>
        <Button type="submit" loading={isSubmitting} className="mt-1 h-11">Sign in</Button>
      </form>
      {as === 'owner'
        ? <p className="mt-6 text-[13.5px] text-muted">New here? <Link className="text-wine-700 underline underline-offset-2" to="/register">Create a diary</Link></p>
        : <p className="mt-6 text-[13.5px] text-muted">Beneficiary accounts are created by the diary owner.</p>}
    </AuthShell>
  )
}

const registerSchema = z.object({
  display_name: z.string().trim().min(2, 'Enter your name'),
  handle: z.string().trim().regex(/^[a-z][a-z0-9_]{1,39}$/, 'Lowercase letters, digits and _ (start with a letter)'),
  pronoun: z.enum(['he', 'she', 'they']),
  email: z.string().trim().regex(/^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$/, 'Enter a valid email'),
  password: z.string().min(10, 'Use at least 10 characters'),
})
type RegisterValues = z.infer<typeof registerSchema>

export function Register() {
  const { session, register: registerOwner } = useAuth()
  const navigate = useNavigate()
  const [error, setError] = useState<string | null>(null)
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<RegisterValues>({
    resolver: zodResolver(registerSchema), defaultValues: { pronoun: 'he' },
  })
  if (session) return <Navigate to={homeFor(session.role)} replace />

  const onSubmit = async (v: RegisterValues) => {
    setError(null)
    try {
      await registerOwner(v)
      navigate('/app', { replace: true })
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Registration failed.')
    }
  }

  return (
    <AuthShell title="Create your diary" subtitle="You will be the owner. You can add beneficiaries later.">
      <form onSubmit={handleSubmit(onSubmit)} noValidate className="flex flex-col gap-4">
        {error && <Alert tone="bad">{error}</Alert>}
        <Field label="Full name" htmlFor="display_name" error={errors.display_name?.message}>
          <Input id="display_name" autoComplete="name" aria-invalid={!!errors.display_name} {...register('display_name')} />
        </Field>
        <div className="grid grid-cols-[1fr_120px] gap-3">
          <Field label="Handle" htmlFor="handle" error={errors.handle?.message}>
            <Input id="handle" placeholder="adam_santos" aria-invalid={!!errors.handle} {...register('handle')} />
          </Field>
          <Field label="Pronoun" htmlFor="pronoun">
            <Select id="pronoun" {...register('pronoun')}><option value="he">he</option><option value="she">she</option><option value="they">they</option></Select>
          </Field>
        </div>
        <Field label="Email" htmlFor="remail" error={errors.email?.message}>
          <Input id="remail" type="email" autoComplete="email" aria-invalid={!!errors.email} {...register('email')} />
        </Field>
        <Field label="Password" htmlFor="rpassword" error={errors.password?.message} hint="At least 10 characters.">
          <Input id="rpassword" type="password" autoComplete="new-password" aria-invalid={!!errors.password} {...register('password')} />
        </Field>
        <Button type="submit" loading={isSubmitting} className="mt-1 h-11">Create diary</Button>
      </form>
      <p className="mt-6 text-[13.5px] text-muted">Already have one? <Link className="text-wine-700 underline underline-offset-2" to="/signin">Sign in</Link></p>
    </AuthShell>
  )
}

const inviteSchema = z.object({
  password: z.string().min(10, 'Use at least 10 characters')
    .refine((p) => !(p.toLowerCase() === p && /^[a-z]+$/.test(p)), 'Mix letters with numbers or symbols'),
  confirm: z.string(),
}).refine((v) => v.password === v.confirm, { path: ['confirm'], message: 'The passwords do not match' })
type InviteValues = z.infer<typeof inviteSchema>

/** A beneficiary opens the emailed link and chooses their own password. */
export function AcceptInvite() {
  const { token = '' } = useParams()
  const { adoptToken } = useAuth()
  const navigate = useNavigate()
  const info = useQuery({
    queryKey: ['invite', token],
    queryFn: () => get<{ display_name: string; owner_name: string; email: string; expires_at: string }>(`/api/auth/invites/${encodeURIComponent(token)}`),
    retry: false,
  })
  const [error, setError] = useState<string | null>(null)
  const { register, handleSubmit, formState: { errors, isSubmitting } } = useForm<InviteValues>({ resolver: zodResolver(inviteSchema) })

  const onSubmit = async (v: InviteValues) => {
    setError(null)
    try {
      const t = await post<{ access_token: string; role: 'beneficiary'; display_name: string }>(`/api/auth/invites/${encodeURIComponent(token)}/accept`, { password: v.password })
      adoptToken(t)
      navigate('/portal', { replace: true })
    } catch (e) {
      setError(e instanceof ApiError ? e.message : 'Could not create your account.')
    }
  }

  if (info.isLoading) return <AuthShell title="Opening your invitation" subtitle="One moment…"><p className="text-muted">Checking the link…</p></AuthShell>
  if (info.error || !info.data) {
    return (
      <AuthShell title="This link no longer works" subtitle="Invitation links work once and expire after a few days.">
        <Alert tone="warn">Ask the person who invited you to send a new invitation. If you already created your password, sign in instead.</Alert>
        <Link to="/signin?as=beneficiary" className="mt-6 inline-block text-wine-700 underline underline-offset-2">Go to sign in</Link>
      </AuthShell>
    )
  }
  const d = info.data
  return (
    <AuthShell title={`Welcome, ${d.display_name.split(' ')[0]}`} subtitle={`${d.owner_name} has trusted you with their memories.`}>
      <form onSubmit={handleSubmit(onSubmit)} noValidate className="flex flex-col gap-4">
        {error && <Alert tone="bad">{error}</Alert>}
        <Field label="Your email" htmlFor="inv_email"><Input id="inv_email" type="email" value={d.email} readOnly autoComplete="username" /></Field>
        <Field label="Create a password" htmlFor="inv_pw" error={errors.password?.message} hint="At least 10 characters, with a number or symbol. Only you will know it.">
          <Input id="inv_pw" type="password" autoComplete="new-password" aria-invalid={!!errors.password} {...register('password')} />
        </Field>
        <Field label="Confirm password" htmlFor="inv_pw2" error={errors.confirm?.message}>
          <Input id="inv_pw2" type="password" autoComplete="new-password" aria-invalid={!!errors.confirm} {...register('confirm')} />
        </Field>
        <Button type="submit" loading={isSubmitting} className="mt-1 h-11">Create my account</Button>
        <p className="text-[12.5px] text-muted">What you can see is decided by {d.owner_name}’s written instructions and enforced on the server.</p>
      </form>
    </AuthShell>
  )
}
