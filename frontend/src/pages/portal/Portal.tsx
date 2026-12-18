import { useEffect, useRef, useState } from 'react'
import { Link } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { BookOpen, Eye, FileText, Mail, MessageCircleHeart, RotateCcw, SendHorizonal, ShieldCheck } from 'lucide-react'
import { ApiError, get, post } from '../../services/api'
import type { AssistantAnswer, Memory, PortalOverview } from '../../types/api'
import { Alert, Badge, Button, Card, CardHeader, EmptyState, PageHeader, Spinner, Stat, Textarea } from '../../components/common/ui'
import { AnswerView } from '../../components/assistant/AnswerView'
import { ChangePassword } from '../../components/common/ChangePassword'
import { cx, formatDate } from '../../utils/format'

export function PortalHome() {
  const { data, isLoading, error } = useQuery({ queryKey: ['portal'], queryFn: () => get<PortalOverview>('/api/portal/overview') })
  if (isLoading) return <Spinner />
  if (error || !data) return <Alert tone="bad">{(error as Error)?.message}</Alert>
  const none = data.access.existence + data.access.summary + data.access.verbatim === 0
  return (
    <>
      <PageHeader eyebrow={formatDate(data.today)} title={`Welcome, ${data.beneficiary.display_name.split(' ')[0]}.`}
        description={`${data.owner.display_name} chose what to share with you. Everything here follows ${data.owner.pronoun === 'she' ? 'her' : data.owner.pronoun === 'they' ? 'their' : 'his'} written instructions.`} />
      {none ? (
        <Card><EmptyState icon={<BookOpen className="size-5" />} title="There is no record to share with you yet">Access depends on the owner’s instructions and, for letters, on their release dates.</EmptyState></Card>
      ) : (
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
          <Stat label="Full text" value={data.access.verbatim} hint="Entries or letters you may read in full" icon={<FileText className="size-4" />} />
          <Stat label="Summaries" value={data.access.summary} hint="Entries you may read as summaries" icon={<BookOpen className="size-4" />} />
          <Stat label="Existence only" value={data.access.existence} hint="You may know these exist, not their contents" icon={<Eye className="size-4" />} />
        </div>
      )}
      <div className="mt-6 grid gap-4 sm:grid-cols-3">
        <Link to="/portal/assistant" className="card p-5 hover:border-wine-200"><MessageCircleHeart className="size-5 text-wine-600" /><p className="mt-3 font-semibold">Ask the diary assistant</p><p className="mt-1 text-[13.5px] text-muted">Answers cite the date of each entry used.</p></Link>
        <Link to="/portal/memories" className="card p-5 hover:border-wine-200"><BookOpen className="size-5 text-wine-600" /><p className="mt-3 font-semibold">Browse memories</p><p className="mt-1 text-[13.5px] text-muted">Summaries and entries shared with you.</p></Link>
        <Link to="/portal/letters" className="card p-5 hover:border-wine-200"><Mail className="size-5 text-wine-600" /><p className="mt-3 font-semibold">Letters</p><p className="mt-1 text-[13.5px] text-muted">Letters appear here on their release date.</p></Link>
      </div>
      {data.is_custodian && <div className="mt-6"><Alert tone="neutral" title="You are the custodian of this vault">Custody lets you check the vault’s integrity. It does not give access to private entries.</Alert><CustodyPanel /></div>}
    </>
  )
}

function CustodyPanel() {
  const q = useQuery({ queryKey: ['custody'], queryFn: () => get<{ vault: { valid: boolean; record_count: number }; policy: { version: number; frozen: boolean } }>('/api/custody/status'), retry: false })
  if (q.isLoading) return <Spinner />
  if (q.error) return <p className="mt-2 text-[13px] text-muted">{(q.error as Error).message}</p>
  return <Card className="mt-3 p-4 text-[13.5px] flex items-center gap-3"><ShieldCheck className="size-5 text-ok" />Vault {q.data!.vault.valid ? 'intact' : 'NOT intact'} · {q.data!.vault.record_count} records · policy v{q.data!.policy.version} {q.data!.policy.frozen ? '(frozen)' : ''}</Card>
}

type Turn = { role: 'user'; text: string } | { role: 'assistant'; answer: AssistantAnswer } | { role: 'error'; text: string }
const SUGGESTIONS = ['Did he ever write about me?', 'What did he write about family?', 'Show me the letter to my daughter.', 'What did he think about his business?']

interface HistoryMessage { role: 'user' | 'assistant'; content: string; kind: AssistantAnswer['kind'] | null; citations: AssistantAnswer['citations']; quotes: AssistantAnswer['quotes']; grounded: boolean | null }

function fromHistory(msgs: HistoryMessage[]): Turn[] {
  return msgs.map((m): Turn => m.role === 'user'
    ? { role: 'user', text: m.content }
    : m.kind === 'error'
    ? { role: 'error', text: m.content }
    : { role: 'assistant', answer: { answer: m.content, kind: m.kind ?? 'summary', grounded: m.grounded ?? true, citations: m.citations ?? [], quotes: m.quotes ?? [], provider: {} } })
}

export function Assistant() {
  const qc = useQueryClient()
  const overview = useQuery({ queryKey: ['portal'], queryFn: () => get<PortalOverview>('/api/portal/overview') })
  const historyQ = useQuery({ queryKey: ['assistant-history'], queryFn: () => get<{ messages: HistoryMessage[] }>('/api/assistant/history') })
  const [turns, setTurns] = useState<Turn[] | null>(null)
  const shown: Turn[] = turns ?? fromHistory(historyQ.data?.messages ?? [])
  const [q, setQ] = useState('')
  const endRef = useRef<HTMLDivElement>(null)
  const ask = useMutation({
    mutationFn: (question: string) => post<AssistantAnswer>('/api/assistant/ask', { question }, 100_000),
    onSuccess: (answer) => setTurns((t) => [...(t ?? []), { role: 'assistant', answer }]),
    onError: (e) => setTurns((t) => [...(t ?? []), { role: 'error', text: e instanceof ApiError ? e.message : 'Something went wrong.' }]),
  })
  const fresh = useMutation({
    mutationFn: () => post('/api/assistant/sessions'),
    onSuccess: () => { setTurns([]); qc.invalidateQueries({ queryKey: ['assistant-history'] }) },
  })
  useEffect(() => { endRef.current?.scrollIntoView?.({ behavior: 'smooth', block: 'end' }) }, [turns, ask.isPending, historyQ.data])
  const submit = (text: string) => {
    const question = text.trim()
    if (!question || ask.isPending) return
    setTurns([...shown, { role: 'user', text: question }])
    setQ('')
    ask.mutate(question)
  }
  const provider = overview.data?.ai.provider
  const isMock = provider === 'mock'

  return (
    <div className="flex flex-col min-h-[calc(100dvh-180px)]">
      <PageHeader eyebrow="Diary assistant" title="Ask about the memories shared with you"
        description="The assistant answers only from entries you are allowed to see, never speaks as the owner, and cites each entry’s date."
        actions={shown.length > 0 && <Button variant="secondary" onClick={() => fresh.mutate()} loading={fresh.isPending}><RotateCcw className="size-4" /> New conversation</Button>} />
      {isMock && <div className="mb-4"><Alert tone="warn">Development mode: answers are produced by a deterministic rule-based assistant, not a language model. Authorization and citations are real.</Alert></div>}

      <Card className="flex-1 flex flex-col">
        <div className="flex-1 space-y-5 p-4 sm:p-6" aria-live="polite">
          {historyQ.isLoading && turns === null && <Spinner label="Loading conversation" />}
          {!historyQ.isLoading && shown.length === 0 && (
            <div className="py-6 text-center">
              <MessageCircleHeart className="mx-auto size-8 text-wine-600" />
              <p className="mt-3 font-medium">What would you like to know?</p>
              <p className="mt-1 text-[13px] text-muted">Ask in your own words — about people, places, events or years.</p>
              <div className="mt-4 flex flex-wrap justify-center gap-2">
                {SUGGESTIONS.map((s) => <button key={s} onClick={() => submit(s)} className="rounded-full border border-line bg-white px-3 py-1.5 text-[13px] hover:border-wine-200 hover:bg-wine-50">{s}</button>)}
              </div>
            </div>
          )}
          {shown.map((t, i) => (
            <div key={i} className={cx('flex', t.role === 'user' ? 'justify-end' : 'justify-start')}>
              {t.role === 'user' ? (
                <div className="max-w-[85%] rounded-2xl rounded-br-md bg-wine-600 px-4 py-2.5 text-[15px] text-white whitespace-pre-wrap">{t.text}</div>
              ) : t.role === 'error' ? (
                <div className="max-w-[90%]"><Alert tone="bad">{t.text}</Alert></div>
              ) : (
                <div className="max-w-[92%] rounded-2xl rounded-bl-md border border-line bg-paper px-4 py-3">
                  {t.answer.kind === 'withdrawn' ? <p className="text-[14px] italic text-muted">{t.answer.answer}</p> : <AnswerView answer={t.answer} />}
                  {t.answer.kind === 'no_record' && <p className="mt-2 text-[12px] text-muted">This reply is the same whether or not something exists.</p>}
                </div>
              )}
            </div>
          ))}
          {ask.isPending && <div className="flex"><div className="rounded-2xl border border-line bg-paper px-4 py-3 text-[14px] text-muted"><span className="animate-pulse">Checking what you may see…</span></div></div>}
          <div ref={endRef} />
        </div>
        <form onSubmit={(e) => { e.preventDefault(); submit(q) }} className="border-t border-line p-3 sm:p-4 flex gap-2 items-end">
          <Textarea aria-label="Your question" rows={1} value={q} maxLength={1000} placeholder="Ask a question…"
            onChange={(e) => setQ(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); submit(q) } }}
            className="min-h-10 max-h-40 resize-none" />
          <Button type="submit" aria-label="Send" loading={ask.isPending} disabled={!q.trim()} className="h-10 w-11 px-0 shrink-0">{!ask.isPending && <SendHorizonal className="size-4" />}</Button>
        </form>
        {provider && !isMock && <p className="px-4 pb-3 text-[11.5px] text-muted">Answers are written by an AI model from permitted entries only, and can still contain mistakes. Check the cited entries.</p>}
      </Card>
    </div>
  )
}

export function Account() {
  return (
    <>
      <PageHeader eyebrow="Account" title="Your account" />
      <div className="max-w-xl"><ChangePassword /></div>
    </>
  )
}

export function Memories() {
  const { data, isLoading, error } = useQuery({ queryKey: ['memories'], queryFn: () => get<{ memories: Memory[]; existence_only_count: number }>('/api/portal/memories') })
  if (isLoading) return <Spinner />
  if (error || !data) return <Alert tone="bad">{(error as Error)?.message}</Alert>
  return (
    <>
      <PageHeader eyebrow="Memories" title="Shared with you" description="Summaries are written in the third person and are not the owner’s exact words." />
      {data.existence_only_count > 0 && <div className="mb-4"><Alert>There {data.existence_only_count === 1 ? 'is 1 more entry' : `are ${data.existence_only_count} more entries`} you may know exist, but not read.</Alert></div>}
      {data.memories.length === 0 ? <Card><EmptyState icon={<BookOpen className="size-5" />} title="There is no record I can share with you here." /></Card> : (
        <div className="grid gap-4 md:grid-cols-2">
          {data.memories.map((m) => (
            <Card key={m.id} as="article" className="p-5">
              <div className="flex items-center justify-between gap-2">
                <p className="eyebrow">{formatDate(m.date)}</p>
                <Badge tone={m.level === 'verbatim' ? 'wine' : 'neutral'}>{m.level === 'verbatim' ? 'Full text' : 'Summary'}</Badge>
              </div>
              {m.title && <h2 className="display mt-2 text-[21px]">{m.title}</h2>}
              {m.level === 'summary' ? <p className="mt-2 text-[14.5px] leading-relaxed">{m.summary}</p> : <p className="prose-diary mt-3 text-[16px]">{m.content}</p>}
            </Card>
          ))}
        </div>
      )}
    </>
  )
}

export function Letters() {
  const { data, isLoading, error } = useQuery({ queryKey: ['letters'], queryFn: () => get<Memory[]>('/api/portal/letters') })
  if (isLoading) return <Spinner />
  if (error || !data) return <Alert tone="bad">{(error as Error)?.message}</Alert>
  return (
    <>
      <PageHeader eyebrow="Letters" title="Letters for you" description="A letter appears here only on or after its release date." />
      {data.length === 0 ? <Card><EmptyState icon={<Mail className="size-5" />} title="No letters to show yet" /></Card> : data.map((l) => (
        <Card key={l.id} as="article" className="mb-6 overflow-hidden">
          <CardHeader title={<span className="display text-[24px] font-normal">{l.title}</span>} description={`Written ${formatDate(l.date)} · shown exactly as written`} icon={<Mail className="size-5" />} />
          <div className="px-5 sm:px-10 pb-8"><p className="prose-diary">{l.content}</p></div>
        </Card>
      ))}
    </>
  )
}
