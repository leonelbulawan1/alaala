import { Link } from 'react-router-dom'

export function LogoMark({ className = 'size-8' }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={className} aria-hidden>
      <rect width="32" height="32" rx="8" fill="#801B32" />
      <path d="M10 22.5 16 8l6 14.5M12.4 17h7.2" fill="none" stroke="#FAF9F8" strokeWidth="2.2" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  )
}

export function Logo({ to = '/' }: { to?: string }) {
  return (
    <Link to={to} className="flex items-center gap-2.5 rounded-md" aria-label="Alaala home">
      <LogoMark />
      <span className="display text-[21px] leading-none">Alaala</span>
    </Link>
  )
}
