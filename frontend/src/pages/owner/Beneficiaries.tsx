import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { Eye, Gavel, KeyRound, ShieldCheck, ShieldOff, UserPlus, Users } from 'lucide-react'
import { get, post, put } from '../../services/api'
import type { BeneficiariesResponse, BeneficiaryRow } from '../../types/api'
import { Alert, Badge, Button, Card, CardHeader, EmptyState, Field, Input, PageHeader, Spinner } from '../../components/common/ui'
import { formatDate, LEVEL_LABEL } from '../../utils/format'

const handle = z.string().trim().regex(/^[a-z][a-z0-9_]{1,39}$/, 'Lowercase letters, digits and _, starting with a letter')
const addSchema = z.object({
  display_name: z.string().trim().min(2, 'Enter a name'),
  handle,
  relationship: z.string().trim().max(80),
  email: z.union([z.literal(''), z.string().trim().regex(/^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$/, 'Enter a valid email')]),
  password: z.string(),
}).refine((v) => !v.email || v.password.length >= 10, { path: ['password'], message: 'Set an initial password (10+ characters)' })
type AddValues = z.infer<typeof addSchema>

const trusteeSchema = z.object({ display_name: z.string().trim().min(2, 'Enter a name'), handle, contact: z.string().trim().max(200) })
type TrusteeValues = z.infer<typeof trusteeSchema>

function LoginForm({ b, onDone }: { b: BeneficiaryRow; onDone: () => void }) {
  const qc = useQueryClient()
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const m = useMutation({
    mutationFn: () => post(`/api/beneficiaries/${b.id}/login`, { email: b.has_login ? undefined : email, password }),
    onSuccess: () => { qc.invalidateQueries(); onDone() },
  })
  return (
    <form onSubmit={(e) => { e.preventDefault(); m.mutate() }} className="rounded-lg border border-line bg-paper p-3 grid gap-3 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
      {m.error && <div className="sm:col-span-3"><Alert tone="bad">{(m.error as Error).message}</Alert></div>}
      {b.has_login
        ? <p className="text-[13px] text-muted sm:col-span-1">Login: <span className="text-ink">{b.login_email}</span>. Setting a new password signs them out everywhere.</p>
        : <Field label="Login email" htmlFor={`le_${b.id}`}><Input id={`le_${b.id}`} type="email" value={email} onChange={(e) => setEmail(e.target.value)} /></Field>}
      <Field label={b.has_login ? 'New password' : 'Initial password'} htmlFor={`lp_${b.id}`} hint="10+ characters with a number or symbol">
        <Input id={`lp_${b.id}`} type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
      </Field>
      <Button type="submit" size="sm" loading={m.isPending} disabled={password.length < 10}>{b.has_login ? 'Reset password' : 'Create login'}</Button>
    </form>
  )
}

function AccessPreview({ b }: { b: BeneficiaryRow }) {
  const q = useQuery({
    queryKey: ['preview', b.handle],
    queryFn: () => get<{ today: string; entries: { id: string; title: string; entry_date: string; level: string }[] }>(`/api/authorization/preview?beneficiary=${b.handle}`),
  })
  if (q.isLoading) return <Spinner label="Asking Prolog" />
  if (q.error) return <Alert tone="bad">{(q.error as Error).message}</Alert>
  const entries = q.data?.entries ?? []
  return (
    <div className="rounded-lg border border-line bg-paper p-3">
      <p className="text-[12px] text-muted mb-2">Decided by Prolog for {formatDate(q.data?.today)}. Only you can see this list.</p>
      {entries.length === 0 ? <p className="text-[13px]">Nothing — {b.display_name} receives the neutral response for every question.</p> : (
        <ul className="space-y-1.5 text-[13px]">{entries.map((e) => (
          <li key={e.id} className="flex items-center justify-between gap-3"><span className="truncate">{e.title} <span className="text-muted">· {formatDate(e.entry_date, { month: 'short', year: 'numeric', day: 'numeric' })}</span></span><Badge tone={e.level === 'verbatim' ? 'wine' : e.level === 'summary' ? 'ok' : 'neutral'}>{LEVEL_LABEL[e.level]}</Badge></li>
        ))}</ul>
      )}
    </div>
  )
}

export default function Beneficiaries() {
  const qc = useQueryClient()
  const { data, isLoading, error } = useQuery({ queryKey: ['beneficiaries'], queryFn: () => get<BeneficiariesResponse>('/api/beneficiaries') })
  const [adding, setAdding] = useState(false)
  const [previewing, setPreviewing] = useState<string | null>(null)
  const [loginFor, setLoginFor] = useState<string | null>(null)
  const reinstate = useMutation({ mutationFn: (id: string) => post(`/api/beneficiaries/${id}/reinstate`), onSuccess: () => qc.invalidateQueries() })
  const add = useForm<AddValues>({ resolver: zodResolver(addSchema), defaultValues: { relationship: '', email: '', password: '' } })
  const trustee = useForm<TrusteeValues>({ resolver: zodResolver(trusteeSchema), values: data?.trustee ? { display_name: data.trustee.display_name, handle: data.trustee.handle, contact: data.trustee.contact } : undefined })
  const addMut = useMutation({
    mutationFn: (v: AddValues) => post('/api/beneficiaries', { ...v, email: v.email || undefined, password: v.email ? v.password : undefined }),
    onSuccess: () => { qc.invalidateQueries(); add.reset(); setAdding(false) },
  })
  const revoke = useMutation({ mutationFn: (id: string) => post(`/api/beneficiaries/${id}/revoke`), onSuccess: () => qc.invalidateQueries() })
  const saveTrustee = useMutation({ mutationFn: (v: TrusteeValues) => put('/api/trustee', v), onSuccess: () => qc.invalidateQueries() })

  return (
    <>
      <PageHeader eyebrow="Beneficiaries" title="The people you trust"
        description="Only registered beneficiaries can ever be granted access. What each person may see is written in your legacy policy."
        actions={<Button onClick={() => setAdding((v) => !v)}><UserPlus className="size-4" /> Register beneficiary</Button>} />

      {adding && (
        <Card className="p-5 mb-6">
          <form onSubmit={add.handleSubmit((v) => addMut.mutate(v))} noValidate className="grid gap-4 sm:grid-cols-2">
            {addMut.error && <div className="sm:col-span-2"><Alert tone="bad">{(addMut.error as Error).message}</Alert></div>}
            <Field label="Full name" htmlFor="b_name" error={add.formState.errors.display_name?.message}><Input id="b_name" {...add.register('display_name')} /></Field>
            <Field label="Handle (used in your policy)" htmlFor="b_handle" error={add.formState.errors.handle?.message}><Input id="b_handle" placeholder="maria" {...add.register('handle')} /></Field>
            <Field label="Relationship" htmlFor="b_rel"><Input id="b_rel" placeholder="Daughter" {...add.register('relationship')} /></Field>
            <Field label="Login email (optional)" htmlFor="b_email" error={add.formState.errors.email?.message}><Input id="b_email" type="email" {...add.register('email')} /></Field>
            <Field label="Initial password" htmlFor="b_pw" error={add.formState.errors.password?.message} hint="Only needed when you give them a login (10+ characters with a number or symbol)."><Input id="b_pw" type="password" autoComplete="new-password" {...add.register('password')} /></Field>
            <div className="flex items-end justify-end gap-2"><Button type="button" variant="ghost" onClick={() => setAdding(false)}>Cancel</Button><Button type="submit" loading={addMut.isPending}>Register</Button></div>
          </form>
        </Card>
      )}

      {isLoading ? <Spinner /> : error ? <Alert tone="bad">{(error as Error).message}</Alert> : (
        <div className="grid gap-6 lg:grid-cols-[1.5fr_1fr]">
          <div className="flex flex-col gap-4">
            {data!.beneficiaries.length === 0 && <Card><EmptyState icon={<Users className="size-5" />} title="No beneficiaries yet">Register someone before naming them in your policy.</EmptyState></Card>}
            {data!.beneficiaries.map((b) => (
              <Card key={b.id} className="p-5">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <p className="font-semibold">{b.display_name} <span className="font-normal text-muted">@{b.handle}</span></p>
                    <p className="text-[13px] text-muted">{b.relationship || 'Beneficiary'} · {b.has_login ? b.login_email : 'No login'}</p>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    <Badge tone={b.status === 'active' ? 'ok' : 'neutral'}>{b.status}</Badge>
                    {b.custody_successor && <Badge tone="wine">Custody successor</Badge>}
                  </div>
                </div>
                <div className="mt-4 grid gap-3 sm:grid-cols-2 text-[13px]">
                  <div>
                    <p className="eyebrow mb-1.5">Protocol</p>
                    {b.protocol ? (
                      <ul className="space-y-1">
                        {b.protocol.grants.map((g) => <li key={g} className="text-ink">✓ {g}</li>)}
                        {b.protocol.denials.map((g) => <li key={g} className="text-bad">✕ {g}</li>)}
                      </ul>
                    ) : <p className="text-muted">No protocol — denied by default.</p>}
                  </div>
                  <div>
                    <p className="eyebrow mb-1.5">Letters</p>
                    {b.releases.length ? b.releases.map((r) => <p key={r.title}>“{r.title}” <span className="text-muted">from {formatDate(r.release_date)}</span></p>) : <p className="text-muted">None scheduled.</p>}
                  </div>
                </div>
                <div className="mt-4 flex flex-wrap gap-2">
                  <Button size="sm" variant="secondary" onClick={() => setPreviewing(previewing === b.handle ? null : b.handle)}><Eye className="size-3.5" /> {previewing === b.handle ? 'Hide' : 'Preview'} access</Button>
                  {b.status === 'active' && <Button size="sm" variant="ghost" onClick={() => setLoginFor(loginFor === b.id ? null : b.id)}><KeyRound className="size-3.5" /> {b.has_login ? 'Reset password' : 'Give a login'}</Button>}
                  {b.status === 'active'
                    ? <Button size="sm" variant="ghost" onClick={() => window.confirm(`Revoke ${b.display_name}? They will lose all access.`) && revoke.mutate(b.id)}><ShieldOff className="size-3.5" /> Revoke</Button>
                    : <Button size="sm" variant="ghost" onClick={() => reinstate.mutate(b.id)}><ShieldCheck className="size-3.5" /> Reinstate</Button>}
                </div>
                {loginFor === b.id && <div className="mt-3"><LoginForm b={b} onDone={() => setLoginFor(null)} /></div>}
                {previewing === b.handle && <div className="mt-3"><AccessPreview b={b} /></div>}
              </Card>
            ))}
          </div>

          <div className="flex flex-col gap-6">
            <Card>
              <CardHeader title="Trustee" icon={<Gavel className="size-[18px]" />} description="Holds custody of the vault after the death trigger. Custody never grants diary content." />
              <form onSubmit={trustee.handleSubmit((v) => saveTrustee.mutate(v))} noValidate className="px-5 pb-5 flex flex-col gap-3">
                {saveTrustee.isSuccess && <Alert tone="ok">Trustee saved.</Alert>}
                {saveTrustee.error && <Alert tone="bad">{(saveTrustee.error as Error).message}</Alert>}
                <Field label="Name" htmlFor="t_name" error={trustee.formState.errors.display_name?.message}><Input id="t_name" {...trustee.register('display_name')} /></Field>
                <Field label="Handle" htmlFor="t_handle" error={trustee.formState.errors.handle?.message}><Input id="t_handle" {...trustee.register('handle')} /></Field>
                <Field label="Contact" htmlFor="t_contact"><Input id="t_contact" {...trustee.register('contact')} /></Field>
                <Button type="submit" variant="secondary" loading={saveTrustee.isPending}>Save trustee</Button>
                {data!.trustee?.unavailable_since && <Alert tone="warn">Unavailable since {formatDate(data!.trustee.unavailable_since)}.</Alert>}
              </form>
            </Card>
            <Card className="p-5 text-[13.5px]">
              <p className="font-semibold">Custody rule</p>
              {data!.custody_rule
                ? <p className="mt-1 text-muted">If the trustee is unavailable for <span className="text-ink">{data!.custody_rule.days} days</span>, custody passes to <span className="text-ink">@{data!.custody_rule.successor}</span>. Prolog evaluates this each time.</p>
                : <p className="mt-1 text-muted">No custody transfer statement in the active policy.</p>}
            </Card>
          </div>
        </div>
      )}
    </>
  )
}
