import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useForm } from 'react-hook-form'
import { zodResolver } from '@hookform/resolvers/zod'
import { z } from 'zod'
import { CheckCircle2, Copy, Eye, Gavel, HelpCircle, KeyRound, Mail, Send, ShieldCheck, ShieldOff, UserPlus, Users, XCircle } from 'lucide-react'
import { get, post, put } from '../../services/api'
import type { BeneficiariesResponse, BeneficiaryRow, InviteResult } from '../../types/api'
import { Alert, Badge, Button, Card, CardHeader, EmptyState, Field, Input, PageHeader, Spinner } from '../../components/common/ui'
import { formatDate, LEVEL_LABEL } from '../../utils/format'

const handle = z.string().trim().regex(/^[a-z][a-z0-9_]{1,39}$/, 'Lowercase letters, digits and _, starting with a letter')
const addSchema = z.object({
  display_name: z.string().trim().min(2, 'Enter a name'),
  handle,
  relationship: z.string().trim().max(80),
  email: z.union([z.literal(''), z.string().trim().regex(/^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$/, 'Enter a valid email')]),
})
type AddValues = z.infer<typeof addSchema>

const trusteeSchema = z.object({ display_name: z.string().trim().min(2, 'Enter a name'), handle, contact: z.string().trim().max(200) })
type TrusteeValues = z.infer<typeof trusteeSchema>

/** What happened to an invitation, with the link as a fallback the owner can send another way. */
function InviteNotice({ inv, name, onClose }: { inv: InviteResult; name: string; onClose?: () => void }) {
  const [copied, setCopied] = useState(false)
  const copy = async () => {
    try { await navigator.clipboard.writeText(inv.link); setCopied(true); setTimeout(() => setCopied(false), 2000) } catch { /* the link stays visible to copy by hand */ }
  }
  const tone = inv.delivery === 'sent' ? 'ok' : inv.delivery === 'failed' ? 'bad' : 'neutral'
  const title = inv.delivery === 'sent' ? `Invitation emailed to ${inv.email}`
    : inv.delivery === 'failed' ? `The email to ${inv.email} could not be sent`
    : 'Send this invitation link yourself'
  return (
    <Alert tone={tone} title={title}>
      <p>{inv.delivery === 'sent'
        ? `${name} will get a link to create their own password. You can also share the link below.`
        : `Email sending is not set up${inv.delivery === 'failed' ? ' correctly' : ''}. Copy the link and send it to ${name} by text, Messenger or email.`}
        {' '}It works once and expires on {formatDate(inv.expires_at)}.</p>
      <div className="mt-2 flex flex-col gap-2 sm:flex-row sm:items-center">
        <code data-testid="invite-link" className="min-w-0 flex-1 truncate rounded bg-white/70 px-2 py-1 text-[12px]">{inv.link}</code>
        <div className="flex gap-2">
          <Button size="sm" variant="secondary" onClick={copy}><Copy className="size-3.5" /> {copied ? 'Copied' : 'Copy link'}</Button>
          {onClose && <Button size="sm" variant="ghost" onClick={onClose}>Done</Button>}
        </div>
      </div>
    </Alert>
  )
}

function InviteForm({ b, onSent }: { b: BeneficiaryRow; onSent: (r: InviteResult) => void }) {
  const qc = useQueryClient()
  const [email, setEmail] = useState(b.invite?.email ?? '')
  const m = useMutation({
    mutationFn: () => post<InviteResult>(`/api/beneficiaries/${b.id}/invite`, { email: email || undefined }),
    onSuccess: (r) => { qc.invalidateQueries({ queryKey: ['beneficiaries'] }); onSent(r) },
  })
  return (
    <form onSubmit={(e) => { e.preventDefault(); m.mutate() }} className="rounded-lg border border-line bg-paper p-3 grid gap-3 sm:grid-cols-[1fr_auto] sm:items-end">
      {m.error && <div className="sm:col-span-2"><Alert tone="bad">{(m.error as Error).message}</Alert></div>}
      <Field label={`${b.display_name}’s email`} htmlFor={`ie_${b.id}`} hint="They choose their own password from the link. Earlier links stop working.">
        <Input id={`ie_${b.id}`} type="email" autoComplete="off" value={email} onChange={(e) => setEmail(e.target.value)} />
      </Field>
      <Button type="submit" size="sm" loading={m.isPending} disabled={!email}><Send className="size-3.5" /> {b.invite ? 'Send new invitation' : 'Send invitation'}</Button>
    </form>
  )
}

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

export type Level = 'existence' | 'summary' | 'verbatim'
const LEVELS: Level[] = ['existence', 'summary', 'verbatim']
type ExplainStep = { step: string; ok: boolean; line: number; fact: string; meaning: string; source: string | null }
type Explanation = { decision: 'allow' | 'deny'; level: Level; title: string; today: string; steps: ExplainStep[]; policy_version: number | null }

const STEP_LABEL: Record<string, string> = {
  registered: 'Registered beneficiary', has_protocol: 'Has a protocol', integrity: 'Integrity check',
  grant: 'Grant', grant_too_low: 'Grant (lower level)', release: 'Letter release', release_pending: 'Letter release',
  no_grant: 'No grant', denied: 'Denial', sealed: 'Sealed letter',
}

/** Prolog's proof trace for one decision: every condition of permitted/4, and the policy line behind it. */
export function WhyPanel({ b, entryId, initial, on }: { b: Pick<BeneficiaryRow, 'handle' | 'display_name'>; entryId: string; initial: Level; on?: string }) {
  const [level, setLevel] = useState<Level>(initial)
  const q = useQuery({
    queryKey: ['explain', b.handle, entryId, level, on ?? ''],
    queryFn: () => get<Explanation>(`/api/authorization/explain?beneficiary=${encodeURIComponent(b.handle)}&entry_id=${encodeURIComponent(entryId)}&level=${level}${on ? `&on=${on}` : ''}`),
  })
  return (
    <div className="mt-2 rounded-lg border border-line bg-white p-3 text-[13px]" data-testid="why-panel">
      <div className="flex flex-wrap items-center gap-2">
        <span className="text-muted">Check {b.display_name}’s access at level</span>
        <div role="group" aria-label="Access level" className="inline-flex rounded-md border border-line overflow-hidden">
          {LEVELS.map((l) => (
            <button key={l} type="button" aria-pressed={l === level} onClick={() => setLevel(l)}
              className={l === level ? 'bg-wine-600 text-white px-2 py-0.5' : 'px-2 py-0.5 hover:bg-wine-50'}>{LEVEL_LABEL[l]}</button>
          ))}
        </div>
      </div>
      {q.isLoading && <div className="mt-2"><Spinner label="Asking Prolog why" /></div>}
      {q.error && <div className="mt-2"><Alert tone="bad">{(q.error as Error).message}</Alert></div>}
      {q.data && (
        <>
          <p className={q.data.decision === 'allow' ? 'mt-3 font-medium text-ok' : 'mt-3 font-medium text-wine-700'}>
            Prolog’s answer: {q.data.decision === 'allow' ? 'Yes — access is proven.' : 'No — access could not be proven.'}
          </p>
          <ol className="mt-2 space-y-2">
            {q.data.steps.map((st, i) => (
              <li key={i} className="flex gap-2">
                {st.ok ? <CheckCircle2 aria-label="passed" className="mt-0.5 size-4 shrink-0 text-ok" />
                  : <XCircle aria-label="failed" className="mt-0.5 size-4 shrink-0 text-wine-600" />}
                <div className="min-w-0">
                  <p><span className="font-medium">{STEP_LABEL[st.step] ?? st.step}:</span> {st.meaning}.</p>
                  {st.source && (
                    <p className="mt-0.5 font-mono text-[12px] text-ink bg-paper rounded px-1.5 py-0.5 inline-block">
                      Policy line {st.line}: {st.source}
                    </p>
                  )}
                  {st.fact !== 'none' && <p className="mt-0.5 font-mono text-[11px] text-muted break-all">Prolog fact: {st.fact}</p>}
                </div>
              </li>
            ))}
          </ol>
          <p className="mt-3 font-mono text-[11px] text-muted break-words">
            permitted(B, E, L, T) :- registered(B), has_protocol(B), integrity_ok(E), grants(B, E, L, T), \+ denied(B, E, L), \+ sealed(E, T).
          </p>
        </>
      )}
    </div>
  )
}

function AccessPreview({ b }: { b: BeneficiaryRow }) {
  const q = useQuery({
    queryKey: ['preview', b.handle],
    queryFn: () => get<{ today: string; entries: { id: string; title: string; entry_date: string; level: string }[] }>(`/api/authorization/preview?beneficiary=${b.handle}`),
  })
  const all = useQuery({
    queryKey: ['entries-for-preview'],
    queryFn: () => get<{ id: string; title: string; entry_date: string }[]>('/api/entries'),
  })
  const [why, setWhy] = useState<string | null>(null)
  if (q.isLoading || all.isLoading) return <Spinner label="Asking Prolog" />
  if (q.error) return <Alert tone="bad">{(q.error as Error).message}</Alert>
  const granted = new Map((q.data?.entries ?? []).map((e) => [e.id, e.level as Level]))
  const rows = [...(all.data ?? [])].sort((x, y) => x.entry_date.localeCompare(y.entry_date))
  return (
    <div className="rounded-lg border border-line bg-paper p-3">
      <p className="text-[12px] text-muted mb-2">
        Decided by Prolog for {formatDate(q.data?.today)}. Only you can see this list. Press <span className="font-medium">Why?</span> to see Prolog’s reasoning and the policy line behind it.
      </p>
      {granted.size === 0 && <p className="text-[13px] mb-2">Nothing — {b.display_name} receives the neutral response for every question.</p>}
      <ul className="space-y-1.5 text-[13px]">{rows.map((e) => {
        const lvl = granted.get(e.id)
        return (
          <li key={e.id}>
            <div className="flex items-center justify-between gap-3">
              <span className="truncate">{e.title} <span className="text-muted">· {formatDate(e.entry_date, { month: 'short', year: 'numeric', day: 'numeric' })}</span></span>
              <span className="flex items-center gap-2 shrink-0">
                {lvl ? <Badge tone={lvl === 'verbatim' ? 'wine' : lvl === 'summary' ? 'ok' : 'neutral'}>{LEVEL_LABEL[lvl]}</Badge>
                  : <Badge tone="neutral">No access</Badge>}
                <button type="button" onClick={() => setWhy(why === e.id ? null : e.id)} aria-expanded={why === e.id}
                  className="inline-flex items-center gap-1 rounded-md border border-line bg-white px-2 py-0.5 text-[12px] hover:border-wine-200 hover:bg-wine-50">
                  <HelpCircle className="size-3.5" /> Why?
                </button>
              </span>
            </div>
            {why === e.id && <WhyPanel b={b} entryId={e.id} initial={lvl ?? 'existence'} />}
          </li>
        )
      })}</ul>
    </div>
  )
}

export default function Beneficiaries() {
  const qc = useQueryClient()
  const { data, isLoading, error } = useQuery({ queryKey: ['beneficiaries'], queryFn: () => get<BeneficiariesResponse>('/api/beneficiaries') })
  const [adding, setAdding] = useState(false)
  const [previewing, setPreviewing] = useState<string | null>(null)
  const [loginFor, setLoginFor] = useState<string | null>(null)
  const [inviteFor, setInviteFor] = useState<string | null>(null)
  const [invites, setInvites] = useState<Record<string, InviteResult>>({})
  const [justAdded, setJustAdded] = useState<{ name: string; invite: InviteResult } | null>(null)
  const reinstate = useMutation({ mutationFn: (id: string) => post(`/api/beneficiaries/${id}/reinstate`), onSuccess: () => qc.invalidateQueries() })
  const add = useForm<AddValues>({ resolver: zodResolver(addSchema), defaultValues: { relationship: '', email: '' } })
  const trustee = useForm<TrusteeValues>({ resolver: zodResolver(trusteeSchema), values: data?.trustee ? { display_name: data.trustee.display_name, handle: data.trustee.handle, contact: data.trustee.contact } : undefined })
  const addMut = useMutation({
    mutationFn: (v: AddValues) => post<{ id: string; invite?: InviteResult }>('/api/beneficiaries', { ...v, email: v.email || undefined }),
    onSuccess: (r, v) => { qc.invalidateQueries(); add.reset(); setAdding(false); setJustAdded(r.invite ? { name: v.display_name, invite: r.invite } : null) },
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
            <Field label="Email (optional)" htmlFor="b_email" error={add.formState.errors.email?.message}
              hint={data?.email_configured ? 'We email them a link to create their own password.' : 'You get a link to send them, so they can create their own password.'}>
              <Input id="b_email" type="email" autoComplete="off" {...add.register('email')} />
            </Field>
            <div className="flex items-end justify-end gap-2 sm:col-span-2"><Button type="button" variant="ghost" onClick={() => setAdding(false)}>Cancel</Button><Button type="submit" loading={addMut.isPending}>Register</Button></div>
          </form>
        </Card>
      )}

      {justAdded && <div className="mb-6"><InviteNotice inv={justAdded.invite} name={justAdded.name} onClose={() => setJustAdded(null)} /></div>}

      {isLoading ? <Spinner /> : error ? <Alert tone="bad">{(error as Error).message}</Alert> : (
        <div className="grid gap-6 lg:grid-cols-[1.5fr_1fr]">
          <div className="flex flex-col gap-4">
            {data!.beneficiaries.length === 0 && <Card><EmptyState icon={<Users className="size-5" />} title="No beneficiaries yet">Register someone before naming them in your policy.</EmptyState></Card>}
            {data!.beneficiaries.map((b) => (
              <Card key={b.id} className="p-5">
                <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                  <div>
                    <p className="font-semibold">{b.display_name} <span className="font-normal text-muted">@{b.handle}</span></p>
                    <p className="text-[13px] text-muted">{b.relationship || 'Beneficiary'} · {b.has_login ? b.login_email : b.invite ? `Invited ${b.invite.email}` : 'No login'}</p>
                  </div>
                  <div className="flex flex-wrap gap-1.5">
                    <Badge tone={b.status === 'active' ? 'ok' : 'neutral'}>{b.status}</Badge>
                    {b.custody_successor && <Badge tone="wine">Custody successor</Badge>}
                    {!b.has_login && b.invite && <Badge tone={b.invite.expired ? 'bad' : 'warn'}><Mail className="size-3" /> {b.invite.expired ? 'Invitation expired' : 'Invitation pending'}</Badge>}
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
                  {b.status === 'active' && b.has_login && <Button size="sm" variant="ghost" onClick={() => setLoginFor(loginFor === b.id ? null : b.id)}><KeyRound className="size-3.5" /> Reset password</Button>}
                  {b.status === 'active' && !b.has_login && <Button size="sm" variant="ghost" onClick={() => setInviteFor(inviteFor === b.id ? null : b.id)}><Send className="size-3.5" /> {b.invite ? 'Resend invitation' : 'Invite by email'}</Button>}
                  {b.status === 'active'
                    ? <Button size="sm" variant="ghost" onClick={() => window.confirm(`Revoke ${b.display_name}? They will lose all access.`) && revoke.mutate(b.id)}><ShieldOff className="size-3.5" /> Revoke</Button>
                    : <Button size="sm" variant="ghost" onClick={() => reinstate.mutate(b.id)}><ShieldCheck className="size-3.5" /> Reinstate</Button>}
                </div>
                {loginFor === b.id && <div className="mt-3"><LoginForm b={b} onDone={() => setLoginFor(null)} /></div>}
                {inviteFor === b.id && <div className="mt-3"><InviteForm b={b} onSent={(r) => { setInvites((x) => ({ ...x, [b.id]: r })); setInviteFor(null) }} /></div>}
                {invites[b.id] && <div className="mt-3"><InviteNotice inv={invites[b.id]} name={b.display_name} onClose={() => setInvites(({ [b.id]: _drop, ...rest }) => rest)} /></div>}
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
