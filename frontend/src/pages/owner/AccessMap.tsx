import { useState } from 'react'
import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { CalendarClock, Grid3x3, Mail, RotateCcw } from 'lucide-react'
import { get } from '../../services/api'
import type { AccessLevel, AccessMatrix } from '../../types/api'
import { Alert, Badge, Button, Card, CardHeader, EmptyState, Input, PageHeader, Spinner } from '../../components/common/ui'
import { cx, formatDate, LEVEL_LABEL } from '../../utils/format'
import { WhyPanel } from './Beneficiaries'

const CELL: Record<AccessLevel | 'none', string> = {
  none: 'bg-white text-[#b9b1b5] border-line',
  existence: 'bg-[#f6ead9] text-[#8A5A12] border-[#ecd6b4]',
  summary: 'bg-[#e3efe8] text-[#2F6B4F] border-[#c6dfd1]',
  verbatim: 'bg-wine-600 text-white border-wine-700',
}
const SHORT: Record<AccessLevel | 'none', string> = { none: '—', existence: 'Exists', summary: 'Summary', verbatim: 'Full' }

function addYears(iso: string, n: number) {
  const d = new Date(iso + 'T00:00:00')
  d.setFullYear(d.getFullYear() + n)
  return d.toISOString().slice(0, 10)
}

/** Owner's view of Prolog's decisions for every beneficiary x entry, on any date. */
export default function AccessMap() {
  const [on, setOn] = useState<string>('')
  const [picked, setPicked] = useState<{ handle: string; name: string; entryId: string; level: AccessLevel } | null>(null)
  const q = useQuery({
    queryKey: ['access-matrix', on],
    queryFn: () => get<AccessMatrix>(`/api/authorization/matrix${on ? `?on=${on}` : ''}`),
    placeholderData: keepPreviousData,
  })
  const data = q.data
  const isFuture = data && data.on !== data.today
  const jump = (d: string) => setOn(d) // keep the open proof: it re-runs for the new date

  return (
    <>
      <PageHeader eyebrow="Access map" title="Who can see what — on any date"
        description="Every cell is decided live by Prolog. Pick a future date to see how sealed letters, custody and your rules play out over time. This is a preview only: it never changes anyone’s real access."
        actions={data && <Badge tone={isFuture ? 'warn' : 'ok'}><CalendarClock className="size-3" /> {isFuture ? `Previewing ${formatDate(data.on)}` : 'Today'}</Badge>} />

      <Card className="mb-5 p-4 sm:p-5">
        <div className="flex flex-wrap items-end gap-3">
          <label className="text-[13px]">
            <span className="mb-1 block font-medium">Preview date</span>
            <Input type="date" aria-label="Preview date" value={on || data?.today || ''} min="1900-01-01" max="2200-12-31"
              onChange={(e) => e.target.value && jump(e.target.value)} className="w-[180px]" />
          </label>
          <Button variant="secondary" size="sm" onClick={() => jump('')}><RotateCcw className="size-3.5" /> Today</Button>
          {data && [5, 10, 20].map((n) => (
            <Button key={n} variant="ghost" size="sm" onClick={() => jump(addYears(data.today, n))}>+{n} years</Button>
          ))}
        </div>
        {data && data.milestones.length > 0 && (
          <div className="mt-4">
            <p className="eyebrow mb-2">Jump to a moment in your policy</p>
            <div className="flex flex-wrap gap-2">
              {data.milestones.map((m) => (
                <button key={m.date + m.label} onClick={() => jump(m.date)}
                  className={cx('rounded-full border px-3 py-1.5 text-[12.5px] hover:border-wine-200 hover:bg-wine-50',
                    data.on === m.date ? 'border-wine-600 bg-wine-50 text-wine-700' : 'border-line bg-white')}>
                  <span className="font-mono">{m.date}</span> · {m.label}
                </button>
              ))}
            </div>
          </div>
        )}
      </Card>

      {q.isLoading && <Spinner label="Asking Prolog" />}
      {q.error && <Alert tone="bad">{(q.error as Error).message}</Alert>}
      {data && data.policy_version === null && <div className="mb-4"><Alert tone="warn">No policy is active yet, so nobody can see anything (deny by default).</Alert></div>}
      {data && data.beneficiaries.length === 0 && <EmptyState icon={<Grid3x3 className="size-6" />} title="No beneficiaries yet">Add beneficiaries to see their access here.</EmptyState>}

      {data && data.beneficiaries.length > 0 && (
        <Card>
          <CardHeader title="Access matrix" icon={<Grid3x3 className="size-[18px]" />}
            description={<>Click any cell to see Prolog’s proof. {q.isFetching && <span className="text-wine-700">Updating…</span>}</>} />
          <div className="overflow-x-auto px-3 pb-4 sm:px-5">
            <table className="w-full border-separate border-spacing-1 text-[13px]" aria-label="Access matrix">
              <thead>
                <tr>
                  <th className="sticky left-0 z-10 bg-white p-2 text-left font-medium text-muted">Entry</th>
                  {data.beneficiaries.map((b) => (
                    <th key={b.handle} className="min-w-[96px] p-2 text-center font-medium">
                      {b.name}<span className="block text-[11px] font-normal text-muted">{b.relationship || `@${b.handle}`}</span>
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {data.entries.map((e) => (
                  <tr key={e.id}>
                    <th scope="row" className="sticky left-0 z-10 max-w-[240px] bg-white p-2 text-left font-normal">
                      <span className="flex items-center gap-1.5 font-medium">{e.entry_type === 'letter' && <Mail className="size-3.5 text-wine-600" />}{e.title}</span>
                      <span className="text-[11px] text-muted">{formatDate(e.entry_date)}</span>
                    </th>
                    {data.beneficiaries.map((b) => {
                      const lvl = (data.cells[b.handle]?.[e.id] ?? 'none') as AccessLevel | 'none'
                      const active = picked?.handle === b.handle && picked.entryId === e.id
                      return (
                        <td key={b.handle} className="p-0">
                          <button type="button" data-testid={`cell-${b.handle}-${e.id}`} data-level={lvl}
                            aria-label={`${b.name}, ${e.title}: ${lvl === 'none' ? 'no access' : LEVEL_LABEL[lvl]}`}
                            onClick={() => setPicked({ handle: b.handle, name: b.name, entryId: e.id, level: lvl === 'none' ? 'existence' : lvl })}
                            className={cx('w-full rounded-md border px-2 py-2 text-center text-[12px] font-medium transition-colors', CELL[lvl], active && 'ring-2 ring-wine-500 ring-offset-1')}>
                            {SHORT[lvl]}
                          </button>
                        </td>
                      )
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
            <div className="mt-3 flex flex-wrap gap-3 text-[12px] text-muted">
              {(['none', 'existence', 'summary', 'verbatim'] as const).map((l) => (
                <span key={l} className="flex items-center gap-1.5"><span className={cx('inline-block size-3 rounded border', CELL[l])} />{l === 'none' ? 'No access' : LEVEL_LABEL[l]}</span>
              ))}
            </div>
          </div>
          {picked && (
            <div className="border-t border-line p-4 sm:p-5">
              <div className="flex items-center justify-between gap-2">
                <p className="text-[13.5px] font-medium">Why? {picked.name} · {data.entries.find((e) => e.id === picked.entryId)?.title} · on {formatDate(data.on)}</p>
                <Button size="sm" variant="ghost" onClick={() => setPicked(null)}>Close</Button>
              </div>
              <WhyPanel key={`${picked.handle}-${picked.entryId}-${data.on}`} b={{ handle: picked.handle, display_name: picked.name }}
                entryId={picked.entryId} initial={picked.level} on={data.on} />
            </div>
          )}
        </Card>
      )}
    </>
  )
}
