import { useQuery } from '@tanstack/react-query'
import { get } from '../../services/api'
import type { WritingMode, WritingModeCode } from '../../types/api'
import { cx } from '../../utils/format'

export function ModePicker({ value, onChange, defaultMode }: { value: WritingModeCode; onChange: (m: WritingModeCode) => void; defaultMode?: string }) {
  const { data } = useQuery({ queryKey: ['writing-modes'], queryFn: () => get<WritingMode[]>('/api/writing-modes'), staleTime: Infinity })
  return (
    <div role="radiogroup" aria-label="Writing mode" className="grid gap-2 sm:grid-cols-3">
      {(data ?? []).map((m) => (
        <button
          type="button" role="radio" aria-checked={value === m.code} key={m.code} onClick={() => onChange(m.code)}
          className={cx('rounded-lg border px-3.5 py-3 text-left transition-colors',
            value === m.code ? 'border-wine-500 bg-wine-50 ring-1 ring-wine-500' : 'border-line bg-white hover:border-wine-200')}
        >
          <span className="flex items-center justify-between">
            <span className="text-[14px] font-medium">{m.label}</span>
            {defaultMode === m.code && <span className="text-[11px] text-wine-700">default</span>}
          </span>
          <span className="mt-1 block text-[12.5px] leading-snug text-muted">{m.description}</span>
        </button>
      ))}
    </div>
  )
}
