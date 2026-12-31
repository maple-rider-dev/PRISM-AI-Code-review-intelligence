import { readFile } from 'node:fs/promises'
import { expect, type Page, test } from '@playwright/test'

async function openPullRequest(page: Page) {
  await page.goto('/')
  await page.getByRole('link', { name: 'Sign in with GitHub' }).click()
  await page.getByRole('link', { name: /acme\/shop/ }).click()
  await page.getByRole('link', { name: /Find orders/ }).click()
}

async function analyse(page: Page) {
  await openPullRequest(page)
  await page.getByRole('button', { name: 'Analyse this pull request' }).click()
  await expect(page.getByText('2 findings')).toBeVisible({ timeout: 20_000 })
}

test('reviews a pull request from sign-in to deletion', async ({ page }) => {
  const problems: string[] = []
  page.on('pageerror', (error) => problems.push(error.message))
  await analyse(page)

  // Untrusted text stays text, and the invented AI claim was dropped.
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('Find orders <b>faster</b>')
  await expect(page).not.toHaveTitle(/hacked/)
  await expect(page.getByText('Invented finding')).toHaveCount(0)

  const details = page.getByRole('region', { name: 'Finding' })
  await page.getByRole('button', { name: /Possible SQL injection/ }).click()
  await expect(details).toContainText('line 7')
  await expect(details).toContainText('Static analysis from ruff, rule S608')
  await page.getByRole('button', { name: /Division by zero/ }).click()
  await expect(details).toContainText('line 13')
  await expect(details).toContainText('It can be wrong')

  await page.getByLabel('Source').selectOption('AI hypothesis')
  await expect(page.getByText('1 of 2 findings')).toBeVisible()
  await expect(page.getByRole('button', { name: /Possible SQL injection/ })).toHaveCount(0)

  const download = page.waitForEvent('download')
  await page.getByRole('link', { name: 'Markdown' }).click()
  const file = await download
  expect(file.suggestedFilename()).toBe('prism-shop-7.md')
  expect(await readFile(await file.path(), 'utf8')).toContain('## AI hypotheses (1)')

  await page.getByRole('link', { name: 'History' }).click()
  await page.getByRole('button', { name: 'Delete the analysis of acme/shop #7' }).click()
  await page.getByRole('button', { name: 'Delete', exact: true }).click()
  await expect(page.getByText('No analyses yet.')).toBeVisible()
  expect(problems).toEqual([])
})

test('works with the keyboard on a small screen', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 })
  await analyse(page)
  await page.getByRole('button', { name: 'Diff', exact: true }).press('Enter')
  const finding = page.getByRole('button', { name: /Division by zero/ })
  await finding.focus()
  // Focus scrolls down to it. Nothing may be cut off at the side.
  await expect(finding).toBeInViewport({ ratio: 1 })
  await page.keyboard.press('Enter')
  await expect(page.getByText('Suggested fix')).toBeVisible()
  const overflow = await page.evaluate(
    () => document.documentElement.scrollWidth - document.documentElement.clientWidth,
  )
  expect(overflow).toBe(0)
})

test('deletes the account and its analyses', async ({ page }) => {
  await analyse(page)
  const address = page.url()
  await page.getByRole('link', { name: 'Repositories' }).click()
  await page.getByRole('button', { name: 'Delete account' }).click()
  await page.getByRole('button', { name: 'Delete', exact: true }).click()
  await expect(page.getByRole('link', { name: 'Sign in with GitHub' })).toBeVisible()
  await page.getByRole('link', { name: 'Sign in with GitHub' }).click()
  await expect(page.getByText('Signed in as')).toBeVisible()
  await page.goto(address)
  await expect(page.getByRole('alert')).toContainText('This analysis does not exist.')
})
