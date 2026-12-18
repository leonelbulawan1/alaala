import { useRef, type ReactNode } from 'react'
import { cx } from '../../utils/format'

const KEYWORDS = new Set(['protocol', 'may', 'not', 'see', 'existence', 'of', 'read', 'summary', 'verbatim', 'full', 'text',
  'entries', 'mentioning', 'tagged', 'about', 'all', 'release', 'letter', 'to', 'when', 'date', 'transfer', 'custody',
  'if', 'trustee', 'unavailable', 'for', 'days', 'default', 'writing', 'mode', 'require', 'check', 'in', 'every'])

/** Display-only highlighter (the real lexer runs on the server). */
export function highlight(line: string): ReactNode[] {
  const out: ReactNode[] = []
  const re = /(#.*$)|("(?:[^"\\]|\\.)*"?)|(\d{4}-\d{2}-\d{2})|(\d+)|([A-Za-z_][A-Za-z0-9_]*)|(>=|<=|==|!=|>|<|=|:)|(\s+)|(.)/g
  let m: RegExpExecArray | null
  let i = 0
  while ((m = re.exec(line))) {
    const [tok, comment, str, date, num, word, op] = m
    const k = i++
    if (comment) out.push(<span key={k} className="text-[#8f878b] italic">{tok}</span>)
    else if (str) out.push(<span key={k} className="text-[#2F6B4F]">{tok}</span>)
    else if (date || num) out.push(<span key={k} className="text-[#8A5A12]">{tok}</span>)
    else if (word && KEYWORDS.has(word)) out.push(<span key={k} className="text-wine-600 font-medium">{tok}</span>)
    else if (word) out.push(<span key={k} className="text-[#3d4f8a]">{tok}</span>)
    else if (op) out.push(<span key={k} className="text-ink/60">{tok}</span>)
    else out.push(<span key={k}>{tok}</span>)
  }
  return out
}

export function PolicyEditor({ value, onChange, errorLine, readOnly, marks }: { value: string; onChange: (v: string) => void; errorLine?: number | null; readOnly?: boolean; marks?: Record<number, string> }) {
  const preRef = useRef<HTMLPreElement>(null)
  const gutterRef = useRef<HTMLDivElement>(null)
  const lines = value.split('\n')
  const sync = (e: React.UIEvent<HTMLTextAreaElement>) => {
    if (preRef.current) { preRef.current.scrollTop = e.currentTarget.scrollTop; preRef.current.scrollLeft = e.currentTarget.scrollLeft }
    if (gutterRef.current) gutterRef.current.scrollTop = e.currentTarget.scrollTop
  }
  const shared = 'font-mono text-[13.5px] leading-[22px] p-4 whitespace-pre tab-size-2'
  return (
    <div className={cx('relative flex overflow-hidden rounded-lg border bg-white', errorLine ? 'border-bad/50' : 'border-line', 'focus-within:ring-2 focus-within:ring-wine-100 focus-within:border-wine-500')}>
      <div ref={gutterRef} aria-hidden className="select-none overflow-hidden border-r border-line bg-paper py-4 text-right font-mono text-[12px] leading-[22px] text-[#a49ca1] min-w-[42px]">
        {lines.map((_, i) => (
          <div key={i} title={marks?.[i + 1]} className={cx('px-2.5', errorLine === i + 1 ? 'bg-bad-bg text-bad font-semibold' : marks?.[i + 1] && 'bg-[#fbf1dd] text-[#8A5A12] font-semibold')}>{i + 1}</div>
        ))}
      </div>
      <div className="relative flex-1 min-w-0">
        <pre ref={preRef} aria-hidden className={cx(shared, 'pointer-events-none absolute inset-0 m-0 overflow-hidden text-ink')}>
          {lines.map((ln, i) => (
            <div key={i} className={cx(errorLine === i + 1 ? 'bg-bad-bg -mx-4 px-4' : marks?.[i + 1] && 'underline decoration-wavy decoration-[#c99a3d] underline-offset-4')}>{highlight(ln)}{'\n'}</div>
          ))}
        </pre>
        <textarea
          aria-label="Legacy policy source"
          spellCheck={false}
          readOnly={readOnly}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          onScroll={sync}
          rows={Math.max(14, lines.length + 1)}
          className={cx(shared, 'relative block w-full resize-y bg-transparent text-transparent caret-ink outline-none overflow-auto selection:bg-wine-100 selection:text-transparent')}
        />
      </div>
    </div>
  )
}
