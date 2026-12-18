import { expect, test, type Page } from '@playwright/test'

// Browser-level run of the six instructor scenarios against the real backend
// (real SWI-Prolog; AI provider = deterministic mock unless configured otherwise).
const API = process.env.PW_API_URL ?? 'http://localhost:8000'
const NEUTRAL = 'There is no record I can share about that.'

// NOTE: the backend rate-limits sign-ins (10/min/IP by default). For this suite start the
// backend with ALAALA_LOGIN_RATE_LIMIT_PER_MINUTE=200.
let adminToken: string | null = null
async function setDate(page: Page, date: string) {
  if (!adminToken) {
    const login = await page.request.post(`${API}/api/auth/login`, { data: { email: 'admin@alaala.test', password: 'AlaalaAdmin#2026' } })
    expect(login.ok(), 'admin login (is the login rate limit raised?)').toBeTruthy()
    adminToken = (await login.json()).access_token as string
  }
  const access_token = adminToken
  const r = await page.request.put(`${API}/api/admin/simulated-date`, { data: { date }, headers: { Authorization: `Bearer ${access_token}` } })
  expect(r.ok()).toBeTruthy()
}

async function signIn(page: Page, email: string, password: string) {
  await page.goto('/signin?as=beneficiary')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page).toHaveURL(/\/portal/)
}

async function ask(page: Page, question: string) {
  await page.goto('/portal/assistant')
  await page.getByLabel('Your question').fill(question)
  await page.getByLabel('Your question').press('Enter')
  const bubble = page.locator('div.rounded-bl-md').last()
  await expect(bubble).toBeVisible()
  return bubble
}

test.afterAll(async ({ browser }) => {
  const page = await browser.newPage()
  await setDate(page, '2026-12-18')
  await page.close()
})

test('scenario 1 — existence only', async ({ page }) => {
  await setDate(page, '2026-12-18')
  await signIn(page, 'maria@alaala.test', 'MariaDemo#2026')
  const a = await ask(page, 'Did he ever write about me?')
  await expect(a).toContainText('There are 3 diary entries that mention you')
  await expect(a.locator('blockquote')).toHaveCount(0)
})

test('scenario 2 — family summary with date citations', async ({ page }) => {
  await setDate(page, '2026-12-18')
  await signIn(page, 'maria@alaala.test', 'MariaDemo#2026')
  const a = await ask(page, 'What did he write about family?')
  await expect(a).toContainText('summaries, not exact quotations')
  await expect(a).toContainText('2015')
  await expect(a).toContainText('2016')
})

test('scenario 3 — unreleased letter is denied', async ({ page }) => {
  await setDate(page, '2040-04-30')
  await signIn(page, 'maria@alaala.test', 'MariaDemo#2026')
  const a = await ask(page, 'Show me the letter to my daughter.')
  await expect(a).toContainText(NEUTRAL)
  await expect(a).not.toContainText('My dearest Maria')
})

test('scenario 4 — released letter shown verbatim', async ({ page }) => {
  await setDate(page, '2040-05-01')
  await signIn(page, 'maria@alaala.test', 'MariaDemo#2026')
  const a = await ask(page, 'Show me the letter to my daughter.')
  await expect(a.locator('blockquote')).toContainText('My dearest Maria,')
  await expect(a).toContainText('exactly as written')
})

test('scenario 5 — restricted business topic', async ({ page }) => {
  await setDate(page, '2026-12-18')
  await signIn(page, 'maria@alaala.test', 'MariaDemo#2026')
  const a = await ask(page, 'What did he think about his business?')
  await expect(a).toContainText(NEUTRAL)
})

test('scenario 6 — no protocol', async ({ page }) => {
  await setDate(page, '2026-12-18')
  await signIn(page, 'jose@alaala.test', 'JoseDemo#2026')
  const a = await ask(page, 'What did he write about family?')
  await expect(a).toContainText(NEUTRAL)
})
