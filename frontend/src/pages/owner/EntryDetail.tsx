import { useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, History, Link2, ShieldAlert, ShieldCheck } from 'lucide-react'
import { get, post } from '../../services/api'
import type { Dashboard, EntryDetail as E, WritingModeCode } from '../../types/api'
import { Alert, Badge, Button, Card, CardHeader, Field, PageHeader, Spinner, Textarea } from '../../components/common/ui'
import { DiffView } from '../../components/diary/DiffView'
import { ModePicker } from '../../components/diary/ModePicker'
import { cx, formatDate, formatDateTime, MODE_LABEL, shortHash } from '../../utils/format'

type Tab = 'processed' | 'original' | 'changes'

export default function EntryDetail() {
  const { id } = useParams()
  const navigate = useNavigate()
  const qc = useQueryClient()
  const { data, isLoading, error } = useQuery({ queryKey: ['entry', id], queryFn: () => get<E>(`/api/entries/${id}`) })
  const dash = useQuery({ queryKey: ['dashboard'], queryFn: () => get<Dashboard>('/api/owner/dashboard') })
  const [tab, setTab] = useState<Tab>('processed')
  const [revising, setRevising] = useState(false)
  const [draft, setDraft] = useState('')
  const [mode, setMode] = useState<WritingModeCode>('light_fix')
  const revise = useMutation({
    mutationFn: () => post<E>(`/api/entries/${id}/revisions`, { content: draft, writing_mode: mode }),
    onSuccess: (e) => { qc.invalidateQueries(); setRevising(false); navigate(`/app/diary/${e.id}`) },
  })

  if (isLoading) return <Spinner />
  if (error || !data) return <Alert tone="bad">{(error as Error)?.message ?? 'Entry not found.'}</Alert>
  const frozen = dash.data?.owner.status === 'deceased'

  return (
    <>
      <Link to="/app/diary" className="mb-3 inline-flex items-center gap-1.5 text-[13px] text-muted hover:text-ink"><ArrowLeft className="size-4" /> Diary</Link>
      <PageHeader
        eyebrow={`${data.entry_type === 'letter' ? `Letter to ${data.recipient}` : 'Diary entry'} · ${formatDate(data.entry_date)}`}
        title={data.title}
        actions={data.is_current && !frozen && !revising && (
          <Button variant="secondary" onClick={() => { setDraft(data.original_content); setMode(data.writing_mode); setRevising(true) }}>Add correction</Button>
        )}
      />
      {!data.is_current && <div className="mb-4"><Alert tone="warn">You are viewing an earlier version. A newer correction exists.</Alert></div>}

      <div className="grid gap-6 lg:grid-cols-[1.5fr_1fr]">
        <div className="flex flex-col gap-6">
          {revising && (
            <Card className="p-5 flex flex-col gap-4">
              <p className="font-semibold">New correction</p>
              <p className="text-[13px] text-muted -mt-3">This appends a new version. The current text stays in the history forever.</p>
              {revise.error && <Alert tone="bad">{(revise.error as Error).message}</Alert>}
              <ModePicker value={mode} onChange={setMode} />
              <Field label="Corrected text" htmlFor="rev"><Textarea id="rev" rows={10} value={draft} onChange={(e) => setDraft(e.target.value)} className="font-serif text-[16px]" /></Field>
              <div className="flex justify-end gap-2">
                <Button variant="ghost" onClick={() => setRevising(false)}>Cancel</Button>
                <Button onClick={() => revise.mutate()} loading={revise.isPending} disabled={!draft.trim()}>Append correction</Button>
              </div>
            </Card>
          )}
          <Card>
            <div role="tablist" aria-label="Entry views" className="flex gap-1 border-b border-line px-3 pt-3">
              {(['processed', 'original', 'changes'] as Tab[]).map((t) => (
                <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
                  className={cx('-mb-px border-b-2 px-3 pb-2.5 text-[13.5px] font-medium', tab === t ? 'border-wine-600 text-wine-700' : 'border-transparent text-muted hover:text-ink')}>
                  {t === 'processed' ? `${MODE_LABEL[data.writing_mode]} version` : t === 'original' ? 'Original' : 'Changes'}
                </button>
              ))}
            </div>
            <div className="p-5 sm:p-7">
              {tab === 'processed' && <p className="prose-diary">{data.processed_content}</p>}
              {tab === 'original' && <p className="prose-diary">{data.original_content}</p>}
              {tab === 'changes' && (
                <div className="space-y-5">
                  <DiffView ops={data.diff} />
                  {data.suggestions.length > 0 && (
                    <div>
                      <p className="eyebrow mb-2">Review notes</p>
                      <ul className="space-y-2">{data.suggestions.map((s, i) => (
                        <li key={i} className="rounded-lg border border-line bg-paper px-3 py-2 text-[13px]"><span className="font-medium">{s.suggestion}</span> <span className="text-muted">— {s.excerpt}</span><span className="block text-muted">{s.explanation}</span></li>
                      ))}</ul>
                    </div>
                  )}
                </div>
              )}
            </div>
          </Card>
        </div>

        <div className="flex flex-col gap-6">
          <Card>
            <CardHeader title="Integrity" icon={data.integrity_ok ? <ShieldCheck className="size-[18px]" /> : <ShieldAlert className="size-[18px] text-bad" />} />
            <dl className="px-5 pb-5 space-y-2.5 text-[13px]">
              <div className="flex justify-between gap-3"><dt className="text-muted">Status</dt><dd>{data.integrity_ok ? <Badge tone="ok">Verified</Badge> : <Badge tone="bad">Not verified</Badge>}</dd></div>
              <div className="flex justify-between gap-3"><dt className="text-muted">Chain position</dt><dd className="tabular-nums">#{data.sequence}</dd></div>
              <div className="flex justify-between gap-3"><dt className="text-muted">Entry hash</dt><dd className="font-mono text-[12px]" title={data.entry_hash}>{shortHash(data.entry_hash)}</dd></div>
              <div className="flex justify-between gap-3"><dt className="text-muted flex items-center gap-1"><Link2 className="size-3.5" /> Previous</dt><dd className="font-mono text-[12px]" title={data.previous_hash}>{shortHash(data.previous_hash)}</dd></div>
              <div className="flex justify-between gap-3"><dt className="text-muted">Sealed</dt><dd>{formatDateTime(data.created_at)}</dd></div>
            </dl>
          </Card>
          <Card>
            <CardHeader title="Detected" description="Used by your policy (e.g. “entries mentioning maria”)." />
            <div className="px-5 pb-5 space-y-3 text-[13px]">
              <div><p className="eyebrow mb-1.5">Tags</p><div className="flex flex-wrap gap-1.5">{data.tags.length ? data.tags.map((t) => <Badge key={t}>{t}</Badge>) : <span className="text-muted">None</span>}</div></div>
              <div><p className="eyebrow mb-1.5">Names</p><div className="flex flex-wrap gap-1.5">{data.names.length ? data.names.map((t) => <Badge key={t} tone="wine">{t}</Badge>) : <span className="text-muted">None</span>}</div></div>
              <div><p className="eyebrow mb-1.5">Topics</p><div className="flex flex-wrap gap-1.5">{data.topics.length ? data.topics.map((t) => <Badge key={t}>{t}</Badge>) : <span className="text-muted">None</span>}</div></div>
            </div>
          </Card>
          <Card>
            <CardHeader title="Version history" icon={<History className="size-[18px]" />} />
            <ol className="px-5 pb-5 space-y-3">
              {data.history.map((h, i) => (
                <li key={h.id} className="text-[13px]">
                  <Link to={`/app/diary/${h.id}`} className={cx('block rounded-lg border px-3 py-2', h.id === data.id ? 'border-wine-200 bg-wine-50' : 'border-line hover:bg-paper')}>
                    <span className="font-medium">{i === 0 ? 'Original' : `Correction ${i}`}</span>
                    <span className="text-muted"> · #{h.sequence} · {MODE_LABEL[h.writing_mode]}</span>
                    <span className="block text-muted">{formatDateTime(h.created_at)}</span>
                  </Link>
                </li>
              ))}
            </ol>
          </Card>
        </div>
      </div>
    </>
  )
}
