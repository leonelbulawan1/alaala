import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router-dom'
import { BookOpen, FileCode2, HeartPulse, Mail, PenLine, ShieldAlert, ShieldCheck, Users } from 'lucide-react'
import { get, post } from '../../services/api'
import type { CheckIn, Dashboard as D } from '../../types/api'
import { Alert, Badge, Button, Card, CardHeader, EmptyState, PageHeader, Spinner, Stat } from '../../components/common/ui'
import { formatDate, formatDateTime, MODE_LABEL } from '../../utils/format'

const CHECKIN: Record<CheckIn['status'], { tone: 'ok' | 'warn' | 'bad' | 'neutral'; label: string }> = {
  ok: { tone: 'ok', label: 'Checked in' }, due_soon: { tone: 'warn', label: 'Due soon' },
  overdue: { tone: 'bad', label: 'Overdue' }, never: { tone: 'warn', label: 'Not yet' }, not_required: { tone: 'neutral', label: 'Off' },
}

/** Proof of life: the owner taps once; Prolog's checkin_status/4 decides ok / due soon / overdue. */
function CheckInCard({ c, frozen }: { c: CheckIn; frozen: boolean }) {
  const qc = useQueryClient()
  const m = useMutation({ mutationFn: () => post('/api/owner/check-in'), onSuccess: () => qc.invalidateQueries({ queryKey: ['dashboard'] }) })
  const st = CHECKIN[c.status]
  return (
    <Card>
      <CardHeader title="Proof of life" icon={<HeartPulse className="size-[18px]" />} action={<Badge tone={st.tone}>{st.label}</Badge>} />
      <div className="px-5 pb-5 text-[14px]">
        {c.status === 'not_required' ? (
          <p className="text-muted">Add <code className="font-mono text-[12.5px]">require check in every 30 days</code> to your policy, and your trustee is alerted if you go quiet. It never releases anything by itself.</p>
        ) : (
          <>
            <p className="text-muted">
              {c.status === 'never' ? `Your policy asks you to check in every ${c.interval} days.`
                : c.status === 'overdue' ? `Your last check-in was ${c.days_since} days ago. Your trustee and the administrator can see that it is overdue.`
                : `Last check-in ${c.days_since === 0 ? 'today' : `${c.days_since} day${c.days_since === 1 ? '' : 's'} ago`}. Next by ${c.due_on ? formatDate(c.due_on) : '—'}.`}
            </p>
            {!frozen && <Button className="mt-3 w-full" variant={c.status === 'ok' ? 'secondary' : 'primary'} loading={m.isPending} onClick={() => m.mutate()}><HeartPulse className="size-4" /> I’m okay — check in</Button>}
          </>
        )}
      </div>
    </Card>
  )
}

export default function Dashboard() {
  const { data, isLoading, error } = useQuery({ queryKey: ['dashboard'], queryFn: () => get<D>('/api/owner/dashboard') })
  if (isLoading) return <Spinner />
  if (error || !data) return <Alert tone="bad">{(error as Error)?.message ?? 'Could not load the dashboard.'}</Alert>
  const first = data.owner.display_name.split(' ')[0]
  const frozen = data.owner.status === 'deceased'

  return (
    <>
      <PageHeader
        eyebrow={formatDate(data.today, { weekday: 'long', day: 'numeric', month: 'long', year: 'numeric' })}
        title={`Magandang araw, ${first}.`}
        description="Here is the state of your diary, the people you trust, and the rules that protect them."
        actions={!frozen && <Link to="/app/diary/new" className="inline-flex h-10 items-center gap-2 rounded-lg bg-wine-600 px-4 text-sm font-medium text-white hover:bg-wine-700"><PenLine className="size-4" /> New entry</Link>}
      />
      {frozen && <div className="mb-6"><Alert tone="warn" title="This vault is frozen">The death trigger has been recorded. The policy and diary are preserved exactly as they were and can no longer be changed.</Alert></div>}

      <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
        <Stat label="Entries" value={data.stats.entries} hint={`${data.stats.versions} versions preserved`} icon={<BookOpen className="size-4" />} />
        <Stat label="Letters" value={data.stats.letters} hint="Released by date" icon={<Mail className="size-4" />} />
        <Stat label="Beneficiaries" value={data.stats.beneficiaries} hint="Registered & active" icon={<Users className="size-4" />} />
        <Stat label="Vault" value={data.integrity.valid ? 'Intact' : 'Alert'} hint={`${data.integrity.record_count} records in chain`}
          icon={data.integrity.valid ? <ShieldCheck className="size-4" /> : <ShieldAlert className="size-4 text-bad" />} />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-[1.45fr_1fr]">
        <Card>
          <CardHeader title="Recent entries" description="Only you can see your entries in full." action={<Link className="text-[13px] text-wine-700 hover:underline" to="/app/diary">View all</Link>} />
          {data.recent_entries.length === 0 ? (
            <EmptyState icon={<PenLine className="size-5" />} title="Your diary is empty" action={!frozen && <Link to="/app/diary/new" className="text-wine-700 text-sm underline">Write your first entry</Link>}>Start with one small moment from today.</EmptyState>
          ) : (
            <ul className="divide-y divide-line">
              {data.recent_entries.map((e) => (
                <li key={e.id}>
                  <Link to={`/app/diary/${e.id}`} className="flex items-start gap-4 px-5 py-3.5 hover:bg-paper">
                    <div className="w-14 shrink-0 text-center">
                      <p className="text-[11px] uppercase tracking-wide text-muted">{formatDate(e.entry_date, { month: 'short' })}</p>
                      <p className="text-[20px] font-semibold leading-tight">{formatDate(e.entry_date, { day: 'numeric' })}</p>
                      <p className="text-[11px] text-muted">{formatDate(e.entry_date, { year: 'numeric' })}</p>
                    </div>
                    <div className="min-w-0">
                      <p className="font-medium truncate">{e.title}</p>
                      <p className="text-[13.5px] text-muted line-clamp-2">{e.excerpt}</p>
                      <div className="mt-1.5 flex flex-wrap gap-1.5">
                        {e.entry_type === 'letter' && <Badge tone="wine">Letter</Badge>}
                        {e.tags.slice(0, 3).map((t) => <Badge key={t}>{t}</Badge>)}
                      </div>
                    </div>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Card>

        <div className="flex flex-col gap-6">
          {data.checkin && <CheckInCard c={data.checkin} frozen={frozen} />}
          <Card>
            <CardHeader title="Legacy policy" icon={<FileCode2 className="size-[18px]" />}
              action={<Link className="text-[13px] text-wine-700 hover:underline" to="/app/policy">Open editor</Link>} />
            <div className="px-5 pb-5 text-[14px]">
              {data.policy.active_version ? (
                <div className="flex items-center justify-between">
                  <span>Version {data.policy.active_version}</span>
                  {data.policy.frozen ? <Badge tone="warn">Frozen</Badge> : <Badge tone="ok">Active</Badge>}
                </div>
              ) : <Alert tone="warn">No policy yet — nobody can access anything (deny by default).</Alert>}
              {data.policy.updated_at && <p className="mt-1 text-[12.5px] text-muted">Activated {formatDateTime(data.policy.updated_at)}</p>}
            </div>
          </Card>
          <Card>
            <CardHeader title="Beneficiaries" icon={<Users className="size-[18px]" />}
              action={<Link className="text-[13px] text-wine-700 hover:underline" to="/app/beneficiaries">Manage</Link>} />
            <ul className="px-5 pb-4 space-y-2.5">
              {data.beneficiaries.length === 0 && <li className="text-sm text-muted">No beneficiaries registered yet.</li>}
              {data.beneficiaries.map((b) => (
                <li key={b.handle} className="flex items-center justify-between gap-3 text-[14px]">
                  <span className="truncate">{b.display_name} <span className="text-muted">· {b.relationship || b.handle}</span></span>
                  <Badge tone={b.status === 'active' ? 'ok' : 'neutral'}>{b.status}</Badge>
                </li>
              ))}
            </ul>
          </Card>
          <Card>
            <CardHeader title="Writing modes in use" icon={<PenLine className="size-[18px]" />} />
            <div className="px-5 pb-5 space-y-2 text-[14px]">
              {Object.entries(MODE_LABEL).map(([code, label]) => (
                <div key={code} className="flex items-center justify-between">
                  <span>{label}{data.owner.default_writing_mode === code && <span className="ml-2 text-[12px] text-wine-700">default</span>}</span>
                  <span className="tabular-nums text-muted">{data.stats.by_mode[code] ?? 0}</span>
                </div>
              ))}
            </div>
          </Card>
        </div>
      </div>
    </>
  )
}
