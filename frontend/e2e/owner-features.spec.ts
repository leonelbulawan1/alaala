import { expect, test, type Page } from '@playwright/test'

// Owner features: access map with time travel, policy impact analysis, static analysis.
// Start the backend with ALAALA_LOGIN_RATE_LIMIT_PER_MINUTE=200 (see scenarios.spec.ts).
const SHOTS = process.env.PW_SHOTS // optional folder for screenshots

async function ownerSignIn(page: Page) {
  await page.goto('/signin?as=owner')
  await page.getByLabel('Email').fill('owner@alaala.test')
  await page.getByLabel('Password').fill('AlaalaOwner#2026')
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page).toHaveURL(/\/app/)
}

test('access map: the letter opens on its release date, with a Prolog proof', async ({ page }, info) => {
  await ownerSignIn(page)
  await page.goto('/app/access-map')
  await expect(page.getByRole('table', { name: 'Access matrix' })).toBeVisible()
  const letterRow = page.getByRole('row').filter({ hasText: 'To my daughter' })
  const mariaLetter = letterRow.locator('button[data-testid^="cell-maria-"]')
  await expect(mariaLetter).toHaveAttribute('data-level', 'none')

  await page.getByRole('button', { name: /2040-05-01 · .*opens for maria/ }).click()
  await expect(mariaLetter).toHaveAttribute('data-level', 'verbatim')
  await mariaLetter.click()
  await expect(page.getByTestId('why-panel')).toContainText('Yes — access is proven')
  if (SHOTS && info.project.name === 'desktop') await page.screenshot({ path: `${SHOTS}/access-map.png`, fullPage: true })

  await page.getByRole('button', { name: /2040-04-30 · Day before/ }).click()
  await expect(mariaLetter).toHaveAttribute('data-level', 'none')
  await expect(page.getByTestId('why-panel')).toContainText('No — access could not be proven')
})

test('policy: impact preview and static analysis before activating', async ({ page }, info) => {
  await ownerSignIn(page)
  await page.goto('/app/policy')
  const editor = page.getByLabel('Legacy policy source')
  await expect(editor).not.toHaveValue('')
  const src = await editor.inputValue()
  await editor.fill(src.replace('  may read summary of entries tagged "family"\n',
    '  may read summary of entries tagged "family"\n  may not read summary of entries tagged "celebration"\n  may read summary of entries tagged "family"\n'))

  await page.getByRole('button', { name: 'Validate' }).click()
  await expect(page.getByRole('list', { name: 'Static analysis' })).toContainText('W001')

  await page.getByRole('button', { name: 'Preview impact' }).click()
  const row = page.getByTestId('impact-row').filter({ hasText: "Maria's graduation" })
  await expect(row).toContainText('Summary')
  await expect(row).toContainText('Existence only')
  if (SHOTS && info.project.name === 'desktop') await page.screenshot({ path: `${SHOTS}/policy-impact.png`, fullPage: true })
})

test('invite by email: the beneficiary opens the link, sets a password, and reaches the portal', async ({ page, browser }, info) => {
  await ownerSignIn(page)
  await page.goto('/app/beneficiaries')
  await page.getByRole('button', { name: /Register beneficiary/ }).click()
  const handle = `lito_${info.project.name}`
  await page.getByLabel('Full name').fill('Lito Reyes')
  await page.getByLabel('Handle (used in your policy)').fill(handle)
  await page.getByLabel('Relationship').fill('Nephew')
  await page.getByLabel('Email (optional)').fill(`${handle}@example.com`)
  await page.getByRole('button', { name: 'Register', exact: true }).click()
  const link = await page.getByTestId('invite-link').first().innerText()
  expect(link).toContain('/invite/')

  const guest = await browser.newPage()
  await guest.goto(new URL(link).pathname)
  await expect(guest.getByRole('heading', { name: 'Welcome, Lito' })).toBeVisible()
  await guest.getByLabel('Create a password').fill('LitoPassword#1')
  await guest.getByLabel('Confirm password').fill('LitoPassword#1')
  await guest.getByRole('button', { name: 'Create my account' }).click()
  await expect(guest).toHaveURL(/\/portal/)
  await guest.close()

  await guest.context().close().catch(() => {})
  const again = await browser.newPage()
  await again.goto(new URL(link).pathname)
  await expect(again.getByText('This link no longer works')).toBeVisible()
  await again.close()
})

test('proof of life: the owner checks in from the dashboard', async ({ page }) => {
  await ownerSignIn(page)
  await page.goto('/app')
  await expect(page.getByText('Proof of life')).toBeVisible()
})
