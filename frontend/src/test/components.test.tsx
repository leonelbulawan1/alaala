import { describe, expect, it } from 'vitest'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router-dom'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { AnswerView } from '../components/assistant/AnswerView'
import { DiffView, diffCounts } from '../components/diary/DiffView'
import { highlight } from '../components/policies/PolicyEditor'
import { AuthProvider } from '../hooks/useAuth'
import { SignIn } from '../pages/Auth'
import { Disclaimer } from '../components/common/ui'
import type { AssistantAnswer } from '../types/api'

const base: AssistantAnswer = { answer: '', kind: 'summary', grounded: true, citations: [], quotes: [], provider: {} }

describe('AnswerView', () => {
  it('renders validated citations as dates and drops unknown refs', () => {
    const a: AssistantAnswer = {
      ...base,
      answer: 'He wrote about the fiesta [ref-1] and something else [ref-9].',
      citations: [{ ref: 'ref-1', date: '2015-06-14', title: "Maria's graduation", entry_type: 'text', level: 'summary' }],
    }
    render(<AnswerView answer={a} />)
    expect(screen.getAllByText(/2015/).length).toBeGreaterThan(0)
    expect(screen.queryByText('[ref-9]')).toBeNull()
    expect(screen.queryByText('[ref-1]')).toBeNull()
    expect(screen.getByText(/Maria's graduation/)).toBeInTheDocument()
  })

  it('shows verbatim quotes exactly and labels them', () => {
    const content = 'My dearest Maria,\n\nWith all my love,\nPapa'
    const a: AssistantAnswer = { ...base, kind: 'verbatim', answer: 'Here is the letter [ref-1].',
      citations: [{ ref: 'ref-1', date: '2020-05-01', title: 'To my daughter', entry_type: 'letter', level: 'verbatim' }],
      quotes: [{ ref: 'ref-1', date: '2020-05-01', title: 'To my daughter', entry_type: 'letter', content }] }
    render(<AnswerView answer={a} />)
    expect(screen.getByText(/exactly as written/)).toBeInTheDocument()
    expect(screen.getByText((_, el) => el?.tagName === 'BLOCKQUOTE' && el.textContent === content)).toBeInTheDocument()
  })

  it('marks unverified answers', () => {
    render(<AnswerView answer={{ ...base, kind: 'unverified', grounded: false, answer: 'x' }} />)
    expect(screen.getByText(/Not a verified/)).toBeInTheDocument()
  })
})

describe('DiffView', () => {
  it('shows insertions and deletions', () => {
    const ops = [
      { kind: 'equal' as const, before: 'I went to ', after: 'I went to ' },
      { kind: 'replace' as const, before: 'teh', after: 'the' },
      { kind: 'equal' as const, before: ' store', after: ' store' },
    ]
    render(<DiffView ops={ops} />)
    expect(screen.getByText('teh').tagName).toBe('DEL')
    expect(screen.getByText('the').tagName).toBe('INS')
    expect(diffCounts(ops)).toEqual({ replace: 1 })
  })

  it('reports identical text', () => {
    render(<DiffView ops={[{ kind: 'equal', before: 'same', after: 'same' }]} />)
    expect(screen.getByText(/identical/)).toBeInTheDocument()
  })
})

describe('policy highlighter', () => {
  it('tokenizes keywords, strings and dates', () => {
    const { container } = render(<div>{highlight('release letter "To my daughter" to maria # note')}</div>)
    const spans = [...container.querySelectorAll('span')].map((s) => [s.textContent, s.className])
    expect(spans.find(([t]) => t === 'release')?.[1]).toContain('text-wine-600')
    expect(spans.find(([t]) => t === '"To my daughter"')?.[1]).toContain('2F6B4F')
    expect(spans.find(([t]) => t === '# note')?.[1]).toContain('italic')
    const d = render(<div>{highlight('when date >= 2040-05-01')}</div>)
    expect(d.container.textContent).toBe('when date >= 2040-05-01')
  })
})

describe('SignIn', () => {
  it('validates input on the client', async () => {
    render(
      <QueryClientProvider client={new QueryClient()}>
        <MemoryRouter initialEntries={['/signin']}><AuthProvider><SignIn /></AuthProvider></MemoryRouter>
      </QueryClientProvider>,
    )
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Enter your email')).toBeInTheDocument()
    expect(screen.getByText('Enter your password')).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Email'), 'not-an-email')
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }))
    expect(await screen.findByText('Enter a valid email')).toBeInTheDocument()
  })
})

it('shows the required legal disclaimer text', () => {
  render(<Disclaimer />)
  expect(screen.getByText(/Letter of Wishes is a personal message and is not a legally valid will or legal document\. MMK – Maalaala Mo Kaya is an academic software project and does not provide legal advice\./)).toBeInTheDocument()
})
