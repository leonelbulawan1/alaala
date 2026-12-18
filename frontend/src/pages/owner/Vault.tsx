import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Activity, Cpu, RefreshCw, ShieldAlert, ShieldCheck } from 'lucide-react'
import { get, post } from '../../services/api'
import type { ChainReport, SecurityEvent, VaultStatus } from '../../types/api'
import { Alert, Badge, Button, Card, CardHeader, PageHeader, Spinner } from '../../components/common/ui'
import { cx, formatDateTime, shortHash } from '../../utils/format'

const EVENT_LABEL: Record<string, string> = {
  'auth.login': 'Sign in', 'auth.login_failed': 'Failed sign in', 'entry.appended': 'Entry sealed', 'entry.revised': 'Correction appended',
  'policy.activated': 'Policy activated', 'policy.change_rejected': 'Policy change rejected', 'vault.verified': 'Vault verified',
  'assistant.question': 'Assistant question', 'beneficiary.registered': 'Beneficiary registered', 'beneficiary.revoked': 'Beneficiary revoked',
  'owner.death_trigger': 'Death trigger (simulation)', 'portal.direct_access_denied': 'Direct access denied',
  'authorization.unavailable': 'Authorization unavailable', 'simulation.tamper': 'Tamper simulation', 'trustee.set': 'Trustee updated',
  'portal.memories_viewed': 'Memories viewed', 'custody.trustee_unavailability_recorded': 'Trustee unavailability recorded',
}

export default function Vault() {
  const qc = useQueryClient()
  const status = useQuery({ queryKey: ['vault'], queryFn: () => get<VaultStatus>('/api/vault/status') })
  const events = useQuery({ queryKey: ['events'], queryFn: () => get<SecurityEvent[]>('/api/security/events?limit=40') })
  const verify = useMutation({ mutationFn: () => post<ChainReport>('/api/vault/verify'), onSuccess: () => qc.invalidateQueries() })

  if (status.isLoading) return <Spinner />
  if (status.error || !status.data) return <Alert tone="bad">{(status.error as Error)?.message}</Alert>
  const s = status.data
  const ok = s.report.valid

  return (
    <>
      <PageHeader eyebrow="Vault & integrity" title="Proof that nothing changed"
        description="Each entry’s SHA-256 hash covers its content and the previous entry’s hash. Altering, removing or re-ordering any record breaks the chain."
        actions={<Button onClick={() => verify.mutate()} loading={verify.isPending}><RefreshCw className="size-4" /> Verify now</Button>} />

      <div className="grid gap-4 sm:grid-cols-3 mb-6">
        <Card className={cx('p-5', !ok && 'border-bad/40')}>
          <div className="flex items-center gap-2">{ok ? <ShieldCheck className="size-5 text-ok" /> : <ShieldAlert className="size-5 text-bad" />}<p className="font-semibold">{ok ? 'Chain intact' : 'Tampering detected'}</p></div>
          <p className="mt-2 text-[13px] text-muted">{s.report.verified_count} of {s.report.record_count} records verified. {ok ? '' : 'Records after the first failure are withheld from everyone.'}</p>
        </Card>
        <Card className="p-5">
          <div className="flex items-center gap-2"><Cpu className="size-5 text-wine-600" /><p className="font-semibold">Prolog engine</p></div>
          <p className="mt-2 text-[13px] text-muted">{s.prolog.available ? s.prolog.version : 'Unavailable — all access is denied (fail closed).'}</p>
        </Card>
        <Card className="p-5">
          <div className="flex items-center gap-2"><Activity className="size-5 text-wine-600" /><p className="font-semibold">Policy</p></div>
          <p className="mt-2 text-[13px] text-muted">{s.policy.version ? `Version ${s.policy.version}` : 'None'} · {s.policy.frozen ? 'frozen' : 'editable'} · owner {s.owner_status}</p>
        </Card>
      </div>
      {verify.data && <div className="mb-4"><Alert tone={verify.data.valid ? 'ok' : 'bad'}>{verify.data.valid ? 'Verification passed and was recorded in the security log.' : `Verification failed: tampered #${verify.data.tampered_sequences.join(', #') || '—'}, broken links #${verify.data.broken_link_sequences.join(', #') || '—'}.`}</Alert></div>}

      <div className="grid gap-6 lg:grid-cols-[1fr_1.1fr]">
        <Card>
          <CardHeader title="Hash chain" description={<>Trusted head <span className="font-mono">{shortHash(s.vault.head_hash)}</span> · last verified {formatDateTime(s.vault.last_verified_at)}</>} />
          <ol className="px-5 pb-5 flex flex-wrap gap-2" aria-label="Chain records">
            {s.chain.map((c) => (
              <li key={c.sequence} title={`#${c.sequence}: hash ${c.hash_ok ? 'ok' : 'MISMATCH'}, link ${c.link_ok ? 'ok' : 'BROKEN'}`}
                className={cx('grid size-10 place-items-center rounded-lg border text-[12.5px] font-medium tabular-nums',
                  c.hash_ok && c.link_ok ? 'border-[#cfe3d7] bg-ok-bg text-ok' : 'border-[#f2cfcf] bg-bad-bg text-bad')}>
                {c.sequence}
              </li>
            ))}
            {s.chain.length === 0 && <li className="text-sm text-muted">No records yet.</li>}
          </ol>
          <p className="px-5 pb-5 text-[12px] text-muted">Limitation: someone with full database access could rebuild the entire chain. The trusted head hash kept separately, plus audit events, make that detectable; true protection would need off-site anchoring or signatures.</p>
        </Card>
        <Card>
          <CardHeader title="Security events" description="Never contains diary content." />
          {events.isLoading ? <Spinner /> : (
            <ul className="divide-y divide-line max-h-[460px] overflow-auto">
              {(events.data ?? []).map((e) => (
                <li key={e.id} className="flex items-center justify-between gap-3 px-5 py-2.5 text-[13px]">
                  <div className="min-w-0"><p className="truncate">{EVENT_LABEL[e.event_type] ?? e.event_type}</p><p className="text-[11.5px] text-muted">{formatDateTime(e.created_at)}</p></div>
                  <Badge tone={e.outcome === 'allow' ? 'ok' : e.outcome === 'deny' ? 'warn' : e.outcome === 'error' ? 'bad' : 'neutral'}>{e.outcome}</Badge>
                </li>
              ))}
            </ul>
          )}
        </Card>
      </div>
    </>
  )
}
