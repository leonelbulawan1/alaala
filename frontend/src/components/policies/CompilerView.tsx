import type { LexToken } from '../../types/api'
import { cx } from '../../utils/format'

const TOKEN_STYLE: Record<string, string> = {
  KEYWORD: 'bg-wine-50 text-wine-700 border-wine-100',
  IDENT: 'bg-[#eef1fa] text-[#3d4f8a] border-[#dce2f3]',
  STRING: 'bg-[#e3efe8] text-[#2F6B4F] border-[#c6dfd1]',
  DATE: 'bg-[#f6ead9] text-[#8A5A12] border-[#ecd6b4]',
  INTEGER: 'bg-[#f6ead9] text-[#8A5A12] border-[#ecd6b4]',
  OP: 'bg-paper text-ink border-line',
  COLON: 'bg-paper text-ink border-line',
  NEWLINE: 'bg-white text-[#a49ca1] border-dashed border-line',
  INDENT: 'bg-ink text-white border-ink',
  DEDENT: 'bg-ink/70 text-white border-ink/70',
  EOF: 'bg-ink text-white border-ink',
}

/** Stage 1 of the compiler: the lexer's token stream, one row per source line. */
export function TokenStream({ tokens }: { tokens: LexToken[] }) {
  const lines = new Map<number, LexToken[]>()
  for (const t of tokens) lines.set(t.line, [...(lines.get(t.line) ?? []), t])
  return (
    <div>
      <p className="mb-3 text-[12.5px] text-muted">The lexer turns characters into {tokens.length} tokens. Indentation becomes INDENT and DEDENT tokens, like in Python, so the parser can see where a protocol block starts and ends.</p>
      <ol className="max-h-[440px] space-y-1.5 overflow-auto pr-1" aria-label="Token stream">
        {[...lines.entries()].map(([line, toks]) => (
          <li key={line} className="flex gap-2">
            <span className="w-6 shrink-0 pt-1 text-right font-mono text-[11px] text-[#a49ca1]">{line}</span>
            <div className="flex flex-wrap gap-1">
              {toks.map((t, i) => (
                <span key={i} title={`${t.type} at ${t.line}:${t.column}`}
                  className={cx('inline-flex items-baseline gap-1 rounded border px-1.5 py-0.5 font-mono text-[11.5px]', TOKEN_STYLE[t.type] ?? 'bg-paper border-line')}>
                  <span className="text-[9.5px] font-semibold uppercase tracking-wide opacity-70">{t.type}</span>
                  {!['NEWLINE', 'INDENT', 'DEDENT', 'EOF'].includes(t.type) && <span>{t.type === 'STRING' ? `"${t.value}"` : t.value}</span>}
                </span>
              ))}
            </div>
          </li>
        ))}
      </ol>
    </div>
  )
}

type AstNode = { node?: string; [k: string]: unknown }
const HIDE = new Set(['node', 'line', 'column'])

function isNode(v: unknown): v is AstNode { return !!v && typeof v === 'object' && !Array.isArray(v) && 'node' in (v as object) }

function TreeNode({ n }: { n: AstNode }) {
  const attrs = Object.entries(n).filter(([k, v]) => !HIDE.has(k) && !isNode(v) && !(Array.isArray(v) && v.some(isNode)))
  const kids = Object.entries(n).flatMap(([k, v]) => isNode(v) ? [[k, v] as const] : Array.isArray(v) ? v.filter(isNode).map((x) => [k, x] as const) : [])
  return (
    <li className="relative pl-5 before:absolute before:left-1.5 before:top-0 before:h-full before:border-l before:border-line last:before:h-4 after:absolute after:left-1.5 after:top-4 after:w-3 after:border-t after:border-line">
      <div className="inline-flex flex-wrap items-center gap-1.5 rounded-md border border-line bg-white px-2 py-1 mt-1.5">
        <span className="font-mono text-[12px] font-semibold text-wine-700">{n.node}</span>
        {typeof n.line === 'number' && <span className="font-mono text-[10.5px] text-muted">{n.line}:{String(n.column)}</span>}
        {attrs.map(([k, v]) => <span key={k} className="font-mono text-[11.5px]"><span className="text-muted">{k}=</span>{JSON.stringify(v)}</span>)}
      </div>
      {kids.length > 0 && <ul>{kids.map(([k, c], i) => <TreeNode key={k + i} n={c} />)}</ul>}
    </li>
  )
}

/** Stage 2 of the compiler: the abstract syntax tree built by the recursive-descent parser. */
export function SyntaxTree({ ast }: { ast: unknown }) {
  if (!isNode(ast)) return <p className="text-sm text-muted">Validate to see the tree.</p>
  return (
    <div>
      <p className="mb-2 text-[12.5px] text-muted">Each box is a node the parser built; one parser method per grammar rule. Numbers are line:column in your policy.</p>
      <ul className="max-h-[440px] overflow-auto -ml-5" aria-label="Syntax tree"><TreeNode n={ast} /></ul>
    </div>
  )
}
