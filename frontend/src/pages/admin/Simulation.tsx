import { useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { CalendarClock, Hammer, HeartCrack, UserX } from 'lucide-react'
import { get, post, put } from '../../services/api'
import { ChangePassword } from '../../components/common/ChangePassword'
import { Alert, Badge, Button, Card, CardHeader, Field, Input, PageHeader, Spinner } from '../../components/common/ui'
import { formatDate } from '../../utils/format'

interface Overview {
  today: string
  simulation_enabled: boolean
  death_confirmation_phrase: string
  owners: { handle: string; display_name: string; status: string; policy_version: number | null; policy_frozen: boolean; trustee: string | null; trustee_unavailable_since: string | null; custodian: string; checkin: { status: string; days_since: number; interval: number } | null; last_check_in: string | null }[]
}

export default function Simulation() {
  const qc = useQueryClient()
  const { data, isLoading, error } = useQuery({ queryKey: ['admin'], queryFn: () => get<Overview>('/api/admin/overview') })
  const [date, setDate] = useState('')
  const [since, setSince] = useState('')
  const [confirm, setConfirm] = useState('')
  const [seq, setSeq] = useState('1')
  const done = () => qc.invalidateQueries()
  const setDay = useMutation({ mutationFn: (d: string | null) => put('/api/admin/simulated-date', { date: d }), onSuccess: done })
  const [handle, setHandle] = useState('')
  const owner = data?.owners.find((o) => o.handle === handle) ?? data?.owners[0]
  const unavailable = useMutation({ mutationFn: (s: string | null) => put('/api/admin/trustee-unavailable', { owner_handle: owner?.handle, since: s }), onSuccess: done })
  const death = useMutation({ mutationFn: () => post('/api/admin/death-trigger', { owner_handle: owner?.handle, confirmation: confirm }), onSuccess: done })
  const tamper = useMutation({ mutationFn: () => post('/api/admin/simulate-tamper', { owner_handle: owner?.handle, sequence: Number(seq) }), onSuccess: done })

  if (isLoading) return <Spinner />
  if (error || !data) return <Alert tone="bad">{(error as Error)?.message}</Alert>
  const err = [setDay, unavailable, death, tamper].find((m) => m.error)?.error as Error | undefined

  return (
    <>
      <PageHeader eyebrow="Administrator" title="Administration"
        description="Recording a death freezes an owner’s policy permanently. Recording a death here is an administrative act and is not legal proof of death." />
      {err && <div className="mb-4"><Alert tone="bad">{err.message}</Alert></div>}
      {data.owners.length > 1 && (
        <div className="mb-4 max-w-xs"><Field label="Owner" htmlFor="ownersel">
          <select id="ownersel" className="h-10 w-full rounded-lg border border-line bg-white px-3 text-[14px]" value={owner?.handle} onChange={(e) => setHandle(e.target.value)}>
            {data.owners.map((o) => <option key={o.handle} value={o.handle}>{o.display_name} (@{o.handle})</option>)}
          </select>
        </Field></div>
      )}
      {data.owners.length === 0 && <Alert>No diary owners yet.</Alert>}
      {owner && (
        <Card className="mb-6 p-5 grid gap-3 grid-cols-2 sm:grid-cols-5 text-[13.5px]">
          <div><p className="eyebrow">Owner</p><p className="mt-1 font-medium">{owner.display_name}</p></div>
          <div><p className="eyebrow">Status</p><p className="mt-1"><Badge tone={owner.status === 'deceased' ? 'warn' : 'ok'}>{owner.status}</Badge></p></div>
          <div><p className="eyebrow">Policy</p><p className="mt-1">v{owner.policy_version ?? '—'} {owner.policy_frozen && <Badge tone="warn">frozen</Badge>}</p></div>
          <div><p className="eyebrow">Custodian (Prolog)</p><p className="mt-1 font-mono">{owner.custodian}</p></div>
          <div><p className="eyebrow">Proof of life (Prolog)</p><p className="mt-1">{!owner.checkin || owner.checkin.status === 'not_required' ? <span className="text-muted">not required</span>
            : <Badge tone={owner.checkin.status === 'overdue' ? 'bad' : owner.checkin.status === 'ok' ? 'ok' : 'warn'}>{owner.checkin.status.replace('_', ' ')}{owner.checkin.status !== 'never' && ` · ${owner.checkin.days_since}d`}</Badge>}</p></div>
        </Card>
      )}
      <p className="eyebrow mb-3">Operations</p>
      <div className="grid gap-6 lg:grid-cols-2 mb-8">
        <Card>
          <CardHeader title="Record a death" icon={<HeartCrack className="size-[18px]" />} description="Freezes the active policy permanently. This cannot be undone." />
          <div className="px-5 pb-5 flex flex-col gap-3">
            <Field label={`Type “${data.death_confirmation_phrase}”`} htmlFor="confirm"><Input id="confirm" value={confirm} onChange={(e) => setConfirm(e.target.value)} /></Field>
            <Button variant="danger" onClick={() => death.mutate()} disabled={confirm !== data.death_confirmation_phrase || owner?.status === 'deceased'} loading={death.isPending}>Record death and freeze policy</Button>
          </div>
        </Card>
        <Card>
          <CardHeader title="Trustee availability" icon={<UserX className="size-[18px]" />} description={owner?.trustee_unavailable_since ? `Trustee unavailable since ${formatDate(owner.trustee_unavailable_since)}` : 'Trustee is available. Custody is decided by Prolog from this date.'} />
          <div className="px-5 pb-5 flex flex-col gap-3 sm:flex-row sm:items-end">
            <Field label="Unavailable since" htmlFor="since"><Input id="since" type="date" value={since} onChange={(e) => setSince(e.target.value)} /></Field>
            <Button onClick={() => unavailable.mutate(since)} disabled={!since} loading={unavailable.isPending}>Record</Button>
            <Button variant="secondary" onClick={() => unavailable.mutate(null)}>Mark available</Button>
          </div>
        </Card>
        <ChangePassword />
      </div>
      {data.simulation_enabled && <>
      <p className="eyebrow mb-3">Testing tools <span className="normal-case tracking-normal font-normal">(disable with ALAALA_ALLOW_SIMULATION=false)</span></p>
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader title="Simulated date" icon={<CalendarClock className="size-[18px]" />} description={`Release decisions currently use ${formatDate(data.today)}.`} />
          <div className="px-5 pb-5 flex flex-col gap-3 sm:flex-row sm:items-end">
            <Field label="Date" htmlFor="simdate"><Input id="simdate" type="date" value={date} onChange={(e) => setDate(e.target.value)} /></Field>
            <Button onClick={() => setDay.mutate(date)} disabled={!date} loading={setDay.isPending}>Set date</Button>
            <Button variant="secondary" onClick={() => setDay.mutate(null)}>Use real date</Button>
          </div>
          <div className="px-5 pb-5 flex flex-wrap gap-2">
            <Button size="sm" variant="ghost" onClick={() => setDay.mutate('2040-04-30')}>Day before release (2040-04-30)</Button>
            <Button size="sm" variant="ghost" onClick={() => setDay.mutate('2040-05-01')}>Release day (2040-05-01)</Button>
          </div>
        </Card>
        <Card>
          <CardHeader title="Tamper demonstration" icon={<Hammer className="size-[18px]" />} description="Alters one stored record directly in the database (as an attacker with DB access could) to show detection." />
          <div className="px-5 pb-5 flex flex-col gap-3 sm:flex-row sm:items-end">
            <Field label="Chain position" htmlFor="seq"><Input id="seq" type="number" min={1} value={seq} onChange={(e) => setSeq(e.target.value)} /></Field>
            <Button variant="danger" onClick={() => window.confirm('Alter this record in the database?') && tamper.mutate()} loading={tamper.isPending}>Alter record</Button>
          </div>
          {tamper.isSuccess && <div className="px-5 pb-5"><Alert tone="warn">Record altered. Sign in as the owner and open Vault & integrity to see it detected.</Alert></div>}
        </Card>
      </div>
      </>}
    </>
  )
}
