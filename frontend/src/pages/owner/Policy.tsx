import { useEffect, useState } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowRight, CheckCircle2, FileCode2, History, Lock, Play, ScanSearch, TriangleAlert, Info } from 'lucide-react'
import { ApiError, get, post } from '../../services/api'
import type { Diagnostic, PoliciesResponse, PolicyImpact, PolicyPreview, PolicyStatement, PolicyVersion } from '../../types/api'
import { Alert, Badge, Button, Card, CardHeader, PageHeader, Spinner } from '../../components/common/ui'
import { PolicyEditor } from '../../components/policies/PolicyEditor'
import { SyntaxTree, TokenStream } from '../../components/policies/CompilerView'
import { cx, formatDate, formatDateTime, LEVEL_LABEL } from '../../utils/format'

const STARTER = `protocol maria:
  may see existence of entries mentioning maria
  may read summary of entries tagged "family"

release letter "To my daughter" to maria
when date >= 2040-05-01

transfer custody to adam_jr
if trustee unavailable for 90 days

default writing mode: light_fix

require check in every 30 days
`

function StatementCard({ s }: { s: PolicyStatement }) {
  const label = { protocol: 'Protocol', release: 'Letter release', custody: 'Custody transfer', default_writing_mode: 'Default writing mode', checkin: 'Proof of life' }[s.type]
  return (
    <li className="rounded-lg border border-line px-3.5 py-3 text-[13.5px]">
      <p className="eyebrow mb-1">{label}</p>
      {s.type === 'protocol' && (<><p className="font-medium">@{s.beneficiary}</p><ul className="mt-1 space-y-0.5 text-muted">{s.rules?.map((r) => <li key={r}>{r}</li>)}</ul></>)}
      {s.type === 'release' && <p>{s.meaning}</p>}
      {(s.type === 'custody' || s.type === 'checkin') && <p>{s.meaning}</p>}
      {s.type === 'default_writing_mode' && <p className="font-mono">{s.mode}</p>}
    </li>
  )
}

const LVL = (l: string) => (l === 'none' ? 'No access' : LEVEL_LABEL[l])

function Diagnostics({ items }: { items: Diagnostic[] }) {
  if (items.length === 0) return <p className="mt-2 text-[13px] text-ok">Static analysis: no problems found.</p>
  return (
    <ul className="mt-3 space-y-1.5" aria-label="Static analysis">
      {items.map((d, i) => (
        <li key={i} className="flex gap-2 text-[13px]">
          {d.severity === 'warning' ? <TriangleAlert className="mt-0.5 size-4 shrink-0 text-[#8A5A12]" /> : <Info className="mt-0.5 size-4 shrink-0 text-muted" />}
          <span><span className="font-mono text-[12px] text-muted">{d.code} · line {d.line}</span> — {d.message}</span>
        </li>
      ))}
    </ul>
  )
}

function ImpactPanel({ impact }: { impact: PolicyImpact }) {
  return (
    <Card className="p-4 sm:p-5" >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <p className="font-medium flex items-center gap-2"><ScanSearch className="size-4 text-wine-600" /> Impact if you activate this draft</p>
        <div className="flex gap-2"><Badge tone="ok">+{impact.gained} gained</Badge><Badge tone="bad">−{impact.lost} lost</Badge></div>
      </div>
      <p className="mt-1 text-[12.5px] text-muted">Prolog compared the draft with your active policy for every beneficiary and entry, as of {formatDate(impact.on)}. Nothing has been activated.</p>
      {impact.changes.length === 0 ? <p className="mt-3 text-[13.5px]">No one’s access changes.</p> : (
        <div className="mt-3 overflow-x-auto">
          <table className="w-full text-[13px]" aria-label="Access changes">
            <thead><tr className="text-left text-muted"><th className="py-1.5 pr-3 font-medium">Who</th><th className="py-1.5 pr-3 font-medium">Entry</th><th className="py-1.5 font-medium">Change</th></tr></thead>
            <tbody className="divide-y divide-line">
              {impact.changes.map((c) => (
                <tr key={c.beneficiary + c.entry_id} data-testid="impact-row">
                  <td className="py-2 pr-3 font-medium">{c.name}</td>
                  <td className="py-2 pr-3">{c.title}<span className="block text-[11px] text-muted">{formatDate(c.entry_date)}</span></td>
                  <td className="py-2">
                    <span className="inline-flex items-center gap-1.5">
                      <span className="text-muted">{LVL(c.before)}</span><ArrowRight className="size-3.5" />
                      <span className={c.direction === 'gained' ? 'font-medium text-ok' : 'font-medium text-wine-700'}>{LVL(c.after)}</span>
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Card>
  )
}

export default function Policy() {
  const qc = useQueryClient()
  const { data, isLoading, error } = useQuery({ queryKey: ['policies'], queryFn: () => get<PoliciesResponse>('/api/policies') })
  const [source, setSource] = useState('')
  const [result, setResult] = useState<PolicyPreview | null>(null)
  const [syntaxError, setSyntaxError] = useState<ApiError | null>(null)
  const [tab, setTab] = useState<'statements' | 'tokens' | 'ast' | 'prolog'>('statements')
  const [viewing, setViewing] = useState<PolicyVersion | null>(null)

  useEffect(() => { if (data && !source) setSource(data.active?.source ?? STARTER) }, [data, source])

  const validate = useMutation({
    mutationFn: () => post<PolicyPreview>('/api/policies/validate', { source }),
    onSuccess: (r) => { setResult(r); setSyntaxError(null) },
    onError: (e) => { setResult(null); setSyntaxError(e as ApiError) },
  })
  const activate = useMutation({
    mutationFn: () => post<PolicyVersion>('/api/policies/activate', { source }),
    onSuccess: () => { qc.invalidateQueries(); setSyntaxError(null) },
    onError: (e) => setSyntaxError(e as ApiError),
  })
  const impact = useMutation({
    mutationFn: () => post<PolicyImpact>('/api/policies/impact', { source }),
    onSuccess: () => setSyntaxError(null),
    onError: (e) => setSyntaxError(e as ApiError),
  })
  const viewVersion = useMutation({ mutationFn: (v: number) => get<PolicyVersion>(`/api/policies/${v}`), onSuccess: setViewing })

  if (isLoading) return <Spinner />
  if (error || !data) return <Alert tone="bad">{(error as Error)?.message}</Alert>
  const frozen = data.frozen
  const dirty = source !== (data.active?.source ?? '')

  return (
    <>
      <PageHeader eyebrow="Legacy policy" title="Your access instructions"
        description="Written in MMK’s policy language. It is lexed, parsed by a recursive-descent parser, checked, and compiled into Prolog facts. Invalid policies are never activated."
        actions={data.active && <Badge tone={frozen ? 'warn' : 'ok'}>{frozen ? <><Lock className="size-3" /> Frozen · v{data.active.version}</> : <>Active · v{data.active.version}</>}</Badge>} />
      {frozen && <div className="mb-5"><Alert tone="warn" title="Policy frozen">After the death trigger the policy is preserved exactly as it was. Access continues to follow version {data.active?.version}.</Alert></div>}

      <div className="grid gap-6 xl:grid-cols-[1.2fr_1fr]">
        <div className="flex flex-col gap-4 min-w-0">
          <Card className="p-4 sm:p-5">
            <PolicyEditor value={source} onChange={(v) => { setSource(v); setResult(null); setSyntaxError(null); impact.reset() }} errorLine={syntaxError?.line} readOnly={frozen}
              marks={Object.fromEntries((result?.diagnostics ?? impact.data?.diagnostics ?? []).filter((d) => d.severity === 'warning').map((d) => [d.line, d.message]))} />
            {syntaxError && (
              <div className="mt-3"><Alert tone="bad" title={syntaxError.line ? `Line ${syntaxError.line}${syntaxError.column ? `, column ${syntaxError.column}` : ''}` : 'Policy rejected'}>{syntaxError.message}</Alert></div>
            )}
            {result && !syntaxError && (
              <div className="mt-3"><Alert tone="ok" title="Valid policy">{result.statements.length} statements compiled into Prolog facts.{result.warnings.map((w) => <span key={w} className="block text-warn">{w}</span>)}</Alert>
                {result.diagnostics && <Diagnostics items={result.diagnostics} />}</div>
            )}
            {activate.isSuccess && <div className="mt-3"><Alert tone="ok">Activated as version {activate.data.version}.</Alert></div>}
            {!frozen && (
              <div className="mt-4 flex flex-col gap-2 sm:flex-row sm:justify-end">
                <Button variant="secondary" onClick={() => validate.mutate()} loading={validate.isPending}><CheckCircle2 className="size-4" /> Validate</Button>
                <Button variant="secondary" onClick={() => impact.mutate()} loading={impact.isPending} disabled={!dirty}><ScanSearch className="size-4" /> Preview impact</Button>
                <Button onClick={() => window.confirm('Activate this policy? It replaces the current version for every future request.') && activate.mutate()}
                  loading={activate.isPending} disabled={!dirty}><Play className="size-4" /> Activate</Button>
              </div>
            )}
          </Card>
          {impact.data && <ImpactPanel impact={impact.data} />}
          <details className="card p-4 text-[13px]">
            <summary className="cursor-pointer font-medium">Language quick reference</summary>
            <pre className="code-block mt-3 text-[12px]">{`protocol <name>:
  may see existence of entries mentioning <name>
  may read summary of entries tagged "<tag>"
  may read verbatim of entries about "<topic>"
  may not read summary of all entries        # explicit denial — always wins

release letter "<title>" to <name>
when date >= YYYY-MM-DD

transfer custody to <name>
if trustee unavailable for <N> days

default writing mode: verbatim | light_fix | review

require check in every <N> days             # proof of life: alerts, never releases`}</pre>
          </details>
        </div>

        <div className="flex flex-col gap-6 min-w-0">
          <Card>
            <div role="tablist" aria-label="Compiler stages" className="flex gap-1 overflow-x-auto border-b border-line px-3 pt-3">
              {(['statements', 'tokens', 'ast', 'prolog'] as const).map((t) => (
                <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
                  className={cx('-mb-px shrink-0 border-b-2 px-3 pb-2.5 text-[13.5px] font-medium', tab === t ? 'border-wine-600 text-wine-700' : 'border-transparent text-muted hover:text-ink')}>
                  {{ statements: 'Meaning', tokens: '1 · Tokens', ast: '2 · Syntax tree', prolog: '3 · Prolog facts' }[t]}
                </button>
              ))}
            </div>
            <div className="p-4">
              {(() => {
                const statements = result?.statements ?? (!dirty ? data.active?.statements : undefined)
                const facts = result?.prolog_facts ?? (!dirty ? data.active?.compiled_facts : undefined)
                if (!statements) return <p className="text-sm text-muted">Validate the policy to preview what it means.</p>
                if (tab === 'statements') return <ul className="space-y-2">{statements.map((s, i) => <StatementCard key={i} s={s} />)}</ul>
                if (tab === 'prolog') return <pre className="code-block">{facts}</pre>
                if (tab === 'tokens') return result?.tokens ? <TokenStream tokens={result.tokens} /> : <p className="text-sm text-muted">Click Validate to run the lexer.</p>
                return <SyntaxTree ast={result?.ast} />
              })()}
            </div>
          </Card>
          <Card>
            <CardHeader title="Version history" icon={<History className="size-[18px]" />} description="Every activated version is preserved." />
            {data.versions.length === 0 ? <p className="px-5 pb-5 text-sm text-muted">No versions yet. Until a policy is activated, nobody can access anything.</p> : (
              <ul className="divide-y divide-line">
                {data.versions.map((v) => (
                  <li key={v.version} className="flex items-center justify-between gap-3 px-5 py-3 text-[13.5px]">
                    <div className="min-w-0">
                      <p className="font-medium">Version {v.version}</p>
                      <p className="text-[12px] text-muted">{formatDateTime(v.created_at)} · <span className="font-mono">{v.source_hash.slice(0, 10)}</span></p>
                    </div>
                    <div className="flex items-center gap-2">
                      <Badge tone={v.frozen ? 'warn' : v.status === 'active' ? 'ok' : 'neutral'}>{v.frozen ? 'frozen' : v.status}</Badge>
                      <Button size="sm" variant="ghost" onClick={() => viewVersion.mutate(v.version)}><FileCode2 className="size-3.5" /> View</Button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
            {viewing && (
              <div className="border-t border-line p-4">
                <div className="mb-2 flex items-center justify-between"><p className="text-[13px] font-medium">Version {viewing.version} source ({formatDate(viewing.created_at)})</p><Button size="sm" variant="ghost" onClick={() => setViewing(null)}>Close</Button></div>
                <pre className="code-block max-h-72">{viewing.source}</pre>
              </div>
            )}
          </Card>
        </div>
      </div>
    </>
  )
}
