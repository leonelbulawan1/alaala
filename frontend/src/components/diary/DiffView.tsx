import type { DiffOp } from '../../types/api'

/** Inline word diff: removed text struck through, added text highlighted. */
export function DiffView({ ops }: { ops: DiffOp[] }) {
  const changed = ops.some((o) => o.kind !== 'equal')
  if (!changed) return <p className="text-sm text-muted">No changes — the processed text is identical to what you wrote.</p>
  return (
    <div className="prose-diary text-[15.5px]" aria-label="Changes between original and processed text">
      {ops.map((op, i) => {
        if (op.kind === 'equal') return <span key={i}>{op.before}</span>
        return (
          <span key={i}>
            {op.before && <del className="bg-bad-bg text-bad decoration-bad/60 rounded px-0.5">{op.before}</del>}
            {op.after && <ins className="bg-ok-bg text-ok no-underline rounded px-0.5">{op.after}</ins>}
          </span>
        )
      })}
    </div>
  )
}

export function diffCounts(ops: DiffOp[]) {
  return ops.reduce((acc, o) => (o.kind === 'equal' ? acc : { ...acc, [o.kind]: (acc[o.kind] ?? 0) + 1 }), {} as Record<string, number>)
}
