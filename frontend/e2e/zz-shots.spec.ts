import { expect, test } from '@playwright/test'
const OUT = process.env.PW_SHOTS ?? 'test-results/shots'
test.skip(!process.env.PW_SHOTS, 'screenshots only')
async function signIn(page: any, email: string, pw: string, as: string) {
  await page.goto(`/signin?as=${as}`)
  await page.getByLabel('Email').fill(email); await page.getByLabel('Password').fill(pw)
  await page.getByRole('button', { name: 'Sign in' }).click()
  await expect(page).toHaveURL(as === 'owner' ? /\/app/ : /\/portal/)
}
test('owner pages', async ({ page }) => {
  await page.goto('/'); await page.waitForTimeout(500); await page.screenshot({ path: `${OUT}/landing.png`, fullPage: true })
  await signIn(page, 'owner@alaala.test', 'AlaalaOwner#2026', 'owner')
  for (const [p, n] of [['/app', 'dashboard'], ['/app/beneficiaries', 'beneficiaries'], ['/app/policy', 'policy'], ['/app/access-map', 'access-map'], ['/app/diary', 'diary'], ['/app/vault', 'vault']]) {
    await page.goto(p); await page.waitForLoadState('networkidle'); await page.waitForTimeout(400)
    await page.screenshot({ path: `${OUT}/${n}.png`, fullPage: true })
  }
  await page.goto('/app/policy'); await page.getByRole('button', { name: 'Validate' }).click()
  await page.getByRole('tab', { name: '1 · Tokens' }).click(); await page.waitForTimeout(300)
  await page.screenshot({ path: `${OUT}/policy-tokens.png`, fullPage: true })
  await page.getByRole('tab', { name: '2 · Syntax tree' }).click(); await page.waitForTimeout(300)
  await page.screenshot({ path: `${OUT}/policy-tree.png`, fullPage: true })
})
test('beneficiary pages', async ({ page }) => {
  await signIn(page, 'maria@alaala.test', 'MariaDemo#2026', 'beneficiary')
  for (const [p, n] of [['/portal', 'portal'], ['/portal/assistant', 'assistant'], ['/portal/memories', 'memories']]) {
    await page.goto(p); await page.waitForLoadState('networkidle'); await page.waitForTimeout(400)
    await page.screenshot({ path: `${OUT}/${n}.png`, fullPage: true })
  }
})
