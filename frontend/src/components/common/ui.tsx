import { forwardRef, type ButtonHTMLAttributes, type InputHTMLAttributes, type ReactNode, type SelectHTMLAttributes, type TextareaHTMLAttributes } from 'react'
import { AlertTriangle, CheckCircle2, Info, Loader2, XCircle } from 'lucide-react'
import { cx } from '../../utils/format'

type Variant = 'primary' | 'secondary' | 'ghost' | 'danger'
const VARIANTS: Record<Variant, string> = {
  primary: 'bg-wine-600 text-white hover:bg-wine-700 active:bg-wine-800 shadow-sm',
  secondary: 'bg-white text-ink border border-line hover:bg-paper hover:border-wine-200',
  ghost: 'text-ink hover:bg-wine-50',
  danger: 'bg-bad text-white hover:brightness-95',
}

export function Button({ variant = 'primary', size = 'md', loading, className, children, disabled, ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: Variant; size?: 'sm' | 'md'; loading?: boolean }) {
  return (
    <button
      {...rest}
      disabled={disabled || loading}
      className={cx(
        'inline-flex items-center justify-center gap-2 rounded-lg font-medium transition-colors disabled:opacity-50 disabled:cursor-not-allowed whitespace-nowrap',
        size === 'sm' ? 'h-8 px-3 text-[13px]' : 'h-10 px-4 text-sm',
        VARIANTS[variant], className)}
    >
      {loading && <Loader2 className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  )
}

export function Card({ className, children, as: Tag = 'section' }: { className?: string; children: ReactNode; as?: 'section' | 'div' | 'article' }) {
  return <Tag className={cx('card', className)}>{children}</Tag>
}

export function CardHeader({ title, description, action, icon }: { title: ReactNode; description?: ReactNode; action?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="flex items-start justify-between gap-4 px-5 pt-5 pb-3">
      <div className="flex items-start gap-3 min-w-0">
        {icon && <div className="mt-0.5 text-wine-600 shrink-0">{icon}</div>}
        <div className="min-w-0">
          <h2 className="text-[15px] font-semibold leading-tight">{title}</h2>
          {description && <p className="mt-1 text-[13px] text-muted">{description}</p>}
        </div>
      </div>
      {action && <div className="shrink-0">{action}</div>}
    </div>
  )
}

export function PageHeader({ eyebrow, title, description, actions }: { eyebrow?: string; title: string; description?: ReactNode; actions?: ReactNode }) {
  return (
    <header className="flex flex-col gap-4 sm:flex-row sm:items-end sm:justify-between mb-6">
      <div className="min-w-0">
        {eyebrow && <p className="eyebrow mb-1.5">{eyebrow}</p>}
        <h1 className="display text-[28px] sm:text-[32px] leading-tight">{title}</h1>
        {description && <p className="mt-1.5 text-muted max-w-2xl">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </header>
  )
}

type Tone = 'neutral' | 'wine' | 'ok' | 'warn' | 'bad'
const TONES: Record<Tone, string> = {
  neutral: 'bg-paper text-muted border-line',
  wine: 'bg-wine-50 text-wine-700 border-wine-100',
  ok: 'bg-ok-bg text-ok border-[#cfe3d7]',
  warn: 'bg-warn-bg text-warn border-[#f0dfbd]',
  bad: 'bg-bad-bg text-bad border-[#f2cfcf]',
}
export function Badge({ tone = 'neutral', children, className }: { tone?: Tone; children: ReactNode; className?: string }) {
  return <span className={cx('inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-[12px] font-medium leading-5', TONES[tone], className)}>{children}</span>
}

export function Alert({ tone = 'neutral', title, children }: { tone?: 'neutral' | 'ok' | 'warn' | 'bad'; title?: ReactNode; children?: ReactNode }) {
  const Icon = tone === 'ok' ? CheckCircle2 : tone === 'warn' ? AlertTriangle : tone === 'bad' ? XCircle : Info
  return (
    <div role={tone === 'bad' ? 'alert' : 'status'} className={cx('flex gap-3 rounded-lg border px-4 py-3 text-[13.5px]', TONES[tone === 'neutral' ? 'neutral' : tone], tone === 'neutral' && 'text-ink')}>
      <Icon className="size-[18px] shrink-0 mt-px" aria-hidden />
      <div className="min-w-0">
        {title && <p className="font-semibold">{title}</p>}
        {children && <div className={cx(title ? 'mt-0.5' : '', 'break-words')}>{children}</div>}
      </div>
    </div>
  )
}

export function Spinner({ label = 'Loading' }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2 py-10 text-muted text-sm" role="status">
      <Loader2 className="size-4 animate-spin" aria-hidden /> {label}…
    </div>
  )
}

export function EmptyState({ icon, title, children, action }: { icon?: ReactNode; title: string; children?: ReactNode; action?: ReactNode }) {
  return (
    <div className="flex flex-col items-center text-center px-6 py-12">
      {icon && <div className="mb-3 grid size-11 place-items-center rounded-full bg-wine-50 text-wine-600">{icon}</div>}
      <p className="font-medium">{title}</p>
      {children && <p className="mt-1 text-sm text-muted max-w-sm">{children}</p>}
      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

export function Field({ label, hint, error, children, htmlFor }: { label: string; hint?: ReactNode; error?: string; children: ReactNode; htmlFor?: string }) {
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={htmlFor} className="text-[13px] font-medium">{label}</label>
      {children}
      {error ? <p className="text-[12.5px] text-bad">{error}</p> : hint ? <p className="text-[12.5px] text-muted">{hint}</p> : null}
    </div>
  )
}

const inputBase = 'w-full rounded-lg border border-line bg-white px-3 text-[14px] text-ink placeholder:text-[#a49ca1] transition-colors focus:border-wine-500 focus:outline-none focus:ring-2 focus:ring-wine-100 disabled:bg-paper aria-[invalid=true]:border-bad'

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(function Input({ className, ...rest }, ref) {
  return <input ref={ref} {...rest} className={cx(inputBase, 'h-10', className)} />
})

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaHTMLAttributes<HTMLTextAreaElement>>(function Textarea({ className, ...rest }, ref) {
  return <textarea ref={ref} {...rest} className={cx(inputBase, 'py-2.5 leading-relaxed', className)} />
})

export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(function Select({ className, children, ...rest }, ref) {
  return <select ref={ref} {...rest} className={cx(inputBase, 'h-10 pr-8', className)}>{children}</select>
})

export function Stat({ label, value, hint, icon }: { label: string; value: ReactNode; hint?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="card px-4 py-4">
      <div className="flex items-center justify-between">
        <p className="eyebrow">{label}</p>
        {icon && <span className="text-wine-600">{icon}</span>}
      </div>
      <p className="mt-2 text-[26px] font-semibold leading-none tabular-nums">{value}</p>
      {hint && <p className="mt-1.5 text-[12.5px] text-muted">{hint}</p>}
    </div>
  )
}

export function Disclaimer({ compact }: { compact?: boolean }) {
  return (
    <p className={cx('text-muted', compact ? 'text-[12px]' : 'text-[13px]')}>
      Letter of Wishes is a personal message and is not a legally valid will or legal document. MMK – Maalaala Mo Kaya is an academic software project and does not provide legal advice.
    </p>
  )
}
