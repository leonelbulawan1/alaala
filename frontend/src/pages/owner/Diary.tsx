import { useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { useQuery } from '@tanstack/react-query'
import { BookOpen, PenLine, Search } from 'lucide-react'
import { get } from '../../services/api'
import type { EntrySummary } from '../../types/api'
import { Alert, Badge, Card, EmptyState, Input, PageHeader, Select, Spinner } from '../../components/common/ui'
import { formatDate, MODE_LABEL } from '../../utils/format'

export default function Diary() {
  const [q, setQ] = useState('')
  const [type, setType] = useState('')
  const [tag, setTag] = useState('')
  const params = new URLSearchParams()
  if (q.trim()) params.set('q', q.trim())
  if (type) params.set('entry_type', type)
  if (tag) params.set('tag', tag)
  const { data, isLoading, error } = useQuery({
    queryKey: ['entries', q.trim(), type, tag],
    queryFn: () => get<EntrySummary[]>(`/api/entries?${params}`),
  })
  const all = useQuery({ queryKey: ['entries', '', '', ''], queryFn: () => get<EntrySummary[]>('/api/entries') })
  const tags = useMemo(() => [...new Set((all.data ?? []).flatMap((e) => e.tags))].sort(), [all.data])

  return (
    <>
      <PageHeader eyebrow="Diary" title="Your entries" description="Entries are append-only. Corrections are saved as new versions; the originals are always kept."
        actions={<Link to="/app/diary/new" className="inline-flex h-10 items-center gap-2 rounded-lg bg-wine-600 px-4 text-sm font-medium text-white hover:bg-wine-700"><PenLine className="size-4" /> New entry</Link>} />

      <div className="mb-4 grid gap-3 sm:grid-cols-[1fr_160px_160px]">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted" />
          <Input aria-label="Search entries" placeholder="Search titles and text" value={q} onChange={(e) => setQ(e.target.value)} className="pl-9" />
        </div>
        <Select aria-label="Entry type" value={type} onChange={(e) => setType(e.target.value)}>
          <option value="">All types</option><option value="text">Diary entries</option><option value="letter">Letters</option>
        </Select>
        <Select aria-label="Tag" value={tag} onChange={(e) => setTag(e.target.value)}>
          <option value="">All tags</option>{tags.map((t) => <option key={t} value={t}>{t}</option>)}
        </Select>
      </div>

      <Card>
        {isLoading ? <Spinner /> : error ? <div className="p-5"><Alert tone="bad">{(error as Error).message}</Alert></div> : !data?.length ? (
          <EmptyState icon={<BookOpen className="size-5" />} title={q || type || tag ? 'No matching entries' : 'No entries yet'}>
            {q || type || tag ? 'Try a different search or filter.' : 'Your first entry starts the hash chain.'}
          </EmptyState>
        ) : (
          <>
            {/* desktop table */}
            <table className="hidden md:table w-full text-[14px]">
              <thead>
                <tr className="border-b border-line text-left text-[12px] uppercase tracking-wide text-muted">
                  <th className="px-5 py-3 font-medium">Date</th><th className="px-3 py-3 font-medium">Title</th>
                  <th className="px-3 py-3 font-medium">Tags</th><th className="px-3 py-3 font-medium">Mode</th>
                  <th className="px-5 py-3 font-medium text-right">#</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {data.map((e) => (
                  <tr key={e.id} className="hover:bg-paper">
                    <td className="px-5 py-3 whitespace-nowrap text-muted">{formatDate(e.entry_date, { day: 'numeric', month: 'short', year: 'numeric' })}</td>
                    <td className="px-3 py-3">
                      <Link to={`/app/diary/${e.id}`} className="font-medium hover:text-wine-700">{e.title}</Link>
                      {e.entry_type === 'letter' && <Badge tone="wine" className="ml-2">Letter to {e.recipient}</Badge>}
                      {e.supersedes_id && <Badge className="ml-2">Revised</Badge>}
                    </td>
                    <td className="px-3 py-3"><div className="flex flex-wrap gap-1">{e.tags.map((t) => <Badge key={t}>{t}</Badge>)}</div></td>
                    <td className="px-3 py-3 text-muted">{MODE_LABEL[e.writing_mode]}</td>
                    <td className="px-5 py-3 text-right tabular-nums text-muted">{e.sequence}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            {/* mobile list */}
            <ul className="md:hidden divide-y divide-line">
              {data.map((e) => (
                <li key={e.id}>
                  <Link to={`/app/diary/${e.id}`} className="block px-4 py-3.5">
                    <p className="text-[12px] text-muted">{formatDate(e.entry_date)} · {MODE_LABEL[e.writing_mode]}</p>
                    <p className="font-medium">{e.title}</p>
                    <div className="mt-1.5 flex flex-wrap gap-1">
                      {e.entry_type === 'letter' && <Badge tone="wine">Letter</Badge>}
                      {e.tags.map((t) => <Badge key={t}>{t}</Badge>)}
                    </div>
                  </Link>
                </li>
              ))}
            </ul>
          </>
        )}
      </Card>
    </>
  )
}
