import { AlertTriangle, BookMarked, Quote as QuoteIcon } from 'lucide-react'
import type { AssistantAnswer } from '../../types/api'
import { Badge } from '../common/ui'
import { formatDate } from '../../utils/format'

/** Turns [ref-N] tokens into readable date citations. Only refs that the
 *  server validated (present in `citations`) are rendered as citations. */
export function renderWithCitations(text: string, answer: AssistantAnswer) {
  const byRef = new Map(answer.citations.map((c) => [c.ref, c]))
  return text.split(/(\[ref-\d+\])/g).map((part, i) => {
    const m = part.match(/^\[(ref-\d+)\]$/)
    if (!m) return <span key={i}>{part}</span>
    const c = byRef.get(m[1])
    if (!c) return null
    return <sup key={i} className="mx-0.5 rounded bg-wine-50 px-1 text-[11px] font-medium text-wine-700 whitespace-nowrap">{formatDate(c.date, { day: 'numeric', month: 'short', year: 'numeric' })}</sup>
  })
}

export function AnswerView({ answer }: { answer: AssistantAnswer }) {
  return (
    <div className="space-y-3">
      {answer.provider?.fallback && (
        <p className="flex items-center gap-1.5 text-[12px] text-muted"><AlertTriangle className="size-3.5" /> The AI model was unavailable, so Alaala’s built-in assistant answered.</p>
      )}
      {answer.kind === 'unverified' && (
        <p className="flex items-center gap-1.5 text-[12.5px] text-warn"><AlertTriangle className="size-3.5" /> Not a verified, grounded answer.</p>
      )}
      <div className="whitespace-pre-wrap text-[15px] leading-relaxed">{renderWithCitations(answer.answer, answer)}</div>
      {answer.quotes.map((q) => (
        <figure key={q.ref} className="rounded-lg border border-wine-100 bg-white">
          <figcaption className="flex items-center justify-between gap-2 border-b border-line px-4 py-2 text-[12px]">
            <span className="flex items-center gap-1.5 font-medium text-wine-700"><QuoteIcon className="size-3.5" /> Verbatim · exactly as written</span>
            <span className="text-muted">{formatDate(q.date)}</span>
          </figcaption>
          <blockquote className="prose-diary px-4 py-4 sm:px-6 text-[16px]">{q.content}</blockquote>
        </figure>
      ))}
      {answer.citations.length > 0 && (
        <div className="flex flex-wrap items-center gap-1.5 pt-1">
          <BookMarked className="size-3.5 text-muted" />
          {answer.citations.map((c) => (
            <Badge key={c.ref} tone={c.level === 'verbatim' ? 'wine' : 'neutral'}>
              {c.title} · {formatDate(c.date, { day: 'numeric', month: 'short', year: 'numeric' })} · {c.level === 'verbatim' ? 'quoted' : 'summary'}
            </Badge>
          ))}
        </div>
      )}
    </div>
  )
}
