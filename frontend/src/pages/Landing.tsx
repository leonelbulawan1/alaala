import { Link } from 'react-router-dom'
import { ArrowRight, BookLock, FileCode2, Fingerprint, Lock, MessageCircleHeart, Scale, Sparkles } from 'lucide-react'
import { Logo } from '../components/common/Logo'
import { Disclaimer } from '../components/common/ui'

const FEATURES = [
  { icon: BookLock, title: 'An append-only diary', body: 'Entries are never overwritten. Corrections become new versions, and every record is sealed into a SHA-256 hash chain.' },
  { icon: Sparkles, title: 'Three ways to write', body: 'Keep your words exactly (Verbatim), let Alaala tidy spelling and punctuation (Light Fix), or get explained suggestions (Review).' },
  { icon: FileCode2, title: 'Instructions in your own words', body: 'A small policy language — “may read summary of entries tagged family” — compiles into rules that govern every request.' },
  { icon: Scale, title: 'Decided by logic, not guesswork', body: 'A Prolog rule engine denies by default and lets an explicit denial overrule any permission.' },
  { icon: MessageCircleHeart, title: 'An assistant that cites', body: 'Loved ones can ask questions. Answers use only what they are allowed to see, and cite the date of every entry used.' },
  { icon: Fingerprint, title: 'Preserved as you left it', body: 'After the death trigger your policy is frozen. No one — not even the application — can quietly change it.' },
]

export default function Landing() {
  return (
    <div className="min-h-dvh bg-paper">
      <header className="mx-auto flex h-16 max-w-[1160px] items-center justify-between px-4 sm:px-6">
        <Logo />
        <nav className="flex items-center gap-1.5 sm:gap-2" aria-label="Account">
          <Link to="/signin?as=beneficiary" className="hidden sm:inline-flex h-9 items-center rounded-lg px-3 text-[14px] text-ink/80 hover:bg-white">Beneficiary sign in</Link>
          <Link to="/signin?as=owner" className="inline-flex h-9 items-center rounded-lg bg-wine-600 px-3.5 text-[14px] font-medium text-white hover:bg-wine-700">Owner sign in</Link>
        </nav>
      </header>

      <main>
        <section className="mx-auto grid max-w-[1160px] items-center gap-12 px-4 sm:px-6 pt-10 pb-16 lg:grid-cols-[1.1fr_0.9fr] lg:pt-16 lg:pb-24">
          <div>
            <p className="eyebrow text-wine-700">Alaala · My Personal AI Diary</p>
            <h1 className="display mt-4 text-[40px] leading-[1.08] sm:text-[54px]">
              Your memories, kept the way <em className="text-wine-600 not-italic sm:italic">you</em> decide.
            </h1>
            <p className="mt-5 max-w-xl text-[17px] text-muted leading-relaxed">
              Write your days, letters and lessons. Choose who may know they exist, who may read a summary, and who may one day read every word — and when.
            </p>
            <div className="mt-8 flex flex-col gap-3 sm:flex-row">
              <Link to="/signin?as=owner" className="inline-flex h-11 items-center justify-center gap-2 rounded-lg bg-wine-600 px-5 font-medium text-white hover:bg-wine-700">
                Open my diary <ArrowRight className="size-4" />
              </Link>
              <Link to="/signin?as=beneficiary" className="inline-flex h-11 items-center justify-center rounded-lg border border-line bg-white px-5 font-medium hover:border-wine-200">
                I was given access
              </Link>
            </div>
            <p className="mt-4 text-[13px] text-muted">New owner? <Link className="text-wine-700 underline underline-offset-2" to="/register">Create a diary</Link></p>
          </div>

          {/* a quiet visual: a sealed letter and a cited answer */}
          <div className="relative mx-auto w-full max-w-[440px]" aria-hidden>
            <div className="card rotate-[-2deg] px-7 py-7">
              <div className="flex items-center justify-between">
                <p className="eyebrow">Letter · 1 May 2020</p>
                <span className="inline-flex items-center gap-1.5 rounded-full bg-wine-50 px-2.5 py-1 text-[11.5px] font-medium text-wine-700">
                  <Lock className="size-3" /> Sealed until 1 May 2040
                </span>
              </div>
              <p className="display mt-4 text-[24px]">To my daughter</p>
              <div className="mt-4 space-y-2.5">
                <div className="h-2.5 w-full rounded bg-line" /><div className="h-2.5 w-11/12 rounded bg-line" />
                <div className="h-2.5 w-4/5 rounded bg-line" /><div className="h-2.5 w-2/3 rounded bg-line" />
              </div>
            </div>
            <div className="card absolute -bottom-10 -left-3 sm:-left-10 w-[78%] rotate-[1.5deg] px-5 py-4">
              <p className="text-[13px] text-muted">“What did he write about family?”</p>
              <p className="mt-2 text-[13.5px] leading-snug">He wrote that Maria graduated from high school in Bulan…</p>
              <p className="mt-2 text-[11.5px] font-medium text-wine-700">Cited · 14 June 2015</p>
            </div>
          </div>
        </section>

        <section className="border-y border-line bg-white">
          <div className="mx-auto max-w-[1160px] px-4 sm:px-6 py-16">
            <div className="max-w-2xl">
              <p className="eyebrow">What Alaala does</p>
              <h2 className="display mt-2 text-[30px] leading-tight">A diary that keeps its promises</h2>
            </div>
            <div className="mt-10 grid gap-x-10 gap-y-9 sm:grid-cols-2 lg:grid-cols-3">
              {FEATURES.map(({ icon: Icon, title, body }) => (
                <div key={title}>
                  <Icon className="size-5 text-wine-600" />
                  <h3 className="mt-3 font-semibold">{title}</h3>
                  <p className="mt-1.5 text-[14px] text-muted leading-relaxed">{body}</p>
                </div>
              ))}
            </div>
          </div>
        </section>

        <section className="mx-auto max-w-[1160px] px-4 sm:px-6 py-16 grid gap-10 lg:grid-cols-2">
          <div>
            <p className="eyebrow">Privacy</p>
            <h2 className="display mt-2 text-[30px] leading-tight">The assistant never sees what you didn’t share</h2>
          </div>
          <div className="space-y-4 text-[15px] text-muted leading-relaxed">
            <p>Before any entry is retrieved, the policy engine decides what the person asking may know. Only permitted entries are loaded — at the permitted level — and only those reach the AI.</p>
            <p>If someone asks about something they are not allowed to see, they receive the same neutral reply as someone with no access at all: <span className="text-ink">“There is no record I can share about that.”</span> Nothing confirms whether a hidden entry exists.</p>
            <p>The assistant never speaks as you, never invents a memory, and cites the date of every entry it uses.</p>
          </div>
        </section>
      </main>

      <footer className="border-t border-line bg-white">
        <div className="mx-auto flex max-w-[1160px] flex-col gap-4 px-4 sm:px-6 py-8 sm:flex-row sm:items-center sm:justify-between">
          <div className="max-w-2xl"><Disclaimer /></div>
          <div className="flex gap-4 text-[13px]">
            <Link to="/legal" className="text-muted hover:text-ink">Legal disclaimer</Link>
            <span className="text-muted">CS 413 · Sorsogon State University – Bulan Campus</span>
          </div>
        </div>
      </footer>
    </div>
  )
}
