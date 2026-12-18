import { Link } from 'react-router-dom'

/** MMK mark: an open book whose pages form an "M", with a small flame of memory. Original artwork. */
export function LogoMark({ className = 'size-8' }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden>
      <rect width="32" height="32" rx="8" fill="#801B32" />
      <path d="M7 22.5V11.5l4.5 6 4.5-6 4.5 6 4.5-6v11" fill="none" stroke="#FAF9F8" strokeWidth="2.1" strokeLinecap="round" strokeLinejoin="round" />
      <circle cx="16" cy="7.2" r="1.6" fill="#E8B04B" />
    </svg>
  )
}

export function Logo({ to = '/' }: { to?: string }) {
  return (
    <Link to={to} className="flex items-center gap-2.5 rounded-md" aria-label="MMK – Maalaala Mo Kaya home">
      <LogoMark />
      <span className="leading-none">
        <span className="display block text-[21px]">MMK</span>
        <span className="block text-[10.5px] uppercase tracking-[0.14em] text-muted">Maalaala Mo Kaya</span>
      </span>
    </Link>
  )
}
