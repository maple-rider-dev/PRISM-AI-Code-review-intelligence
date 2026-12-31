import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import { me, mockApi, renderAt, signedOut } from './test/api'

const page = (items: unknown[], has_next = false) => Response.json({ items, page: 1, has_next })
const failed = (status: number, code: string, message: string) =>
  Response.json({ error: { code, message, request_id: null } }, { status })

const pull = {
  number: 7,
  title: 'Fix <b>totals</b>',
  state: 'open',
  draft: false,
  author: null,
  base_ref: 'main',
  head_ref: 'fix',
  head_sha: 'a'.repeat(40),
  updated_at: '2026-12-02T00:00:00Z',
}
const pullDetail = {
  ...pull,
  description: '<img src=x onerror=alert(1)>',
  merged: false,
  commits: 1,
  additions: 2,
  deletions: 1,
  changed_files: 1,
  review_status: 'pending',
}
const summary = {
  id: 'an-1',
  owner: 'acme',
  repository: 'shop',
  pull_number: 7,
  title: 'Fix <b>totals</b>',
  head_sha: 'a'.repeat(40),
  status: 'succeeded',
  error: null,
  created_at: '2026-12-31T00:00:00Z',
}
const finding = {
  id: 'f-1',
  source: 'static',
  reporter: 'ruff',
  rule: 'S307',
  category: 'security',
  severity: 'high',
  path: 'app.py',
  start_line: 2,
  end_line: 2,
  evidence: 'eval(x)',
  title: 'Unsafe eval',
  explanation: 'Runs any code.',
  suggestion: null,
}
const aiFinding = {
  ...finding,
  id: 'f-2',
  source: 'ai',
  reporter: 'some-model',
  rule: null,
  category: 'bug',
  severity: 'low',
  start_line: 3,
  end_line: 9,
  evidence: '<script>alert(1)</script>',
  title: '<img src=x onerror=alert(1)>',
  suggestion: 'Do <i>this</i>.',
}
const detail = {
  ...summary,
  findings: [finding, aiFinding],
  skipped: [
    { path: '', reason: 'ai_unavailable' },
    { path: 'a.md', reason: 'unsupported_language' },
    { path: 'b.xyz', reason: 'a_new_code' },
  ],
}
const line = (kind: string, old_line: number | null, new_line: number | null, content: string) => ({
  kind,
  old_line,
  new_line,
  content,
})
const files = {
  files: [
    {
      path: 'app.py',
      previous_path: null,
      status: 'modified',
      additions: 2,
      deletions: 1,
      diff_status: 'parsed',
      hunks: [
        {
          old_start: 1,
          new_start: 1,
          section: '',
          lines: [
            line('context', 1, 1, 'x = input()'),
            line('removed', 2, null, 'old_code()'),
            line('added', null, 2, 'eval(x)'),
            line('added', null, 3, '<script>alert(1)</script>'),
          ],
        },
      ],
    },
    {
      path: 'logo.png',
      previous_path: null,
      status: 'added',
      additions: 0,
      deletions: 0,
      diff_status: 'unavailable',
      hunks: [],
    },
  ],
  truncated: false,
}
const signedIn = { '/api/auth/me': me }
const analysed = {
  ...signedIn,
  '/api/analyses/an-1': () => Response.json(detail),
  '/api/analyses/an-1/files': () => Response.json(files),
}

it('goes from repositories to a finished analysis', async () => {
  let polls = 0
  const fetchMock = mockApi({
    ...analysed,
    '/api/installations': () => page([{ id: 5, account: 'acme' }]),
    '/api/installations/5/repositories?page=1': () =>
      page([{ id: 9, owner: 'acme', name: 'shop', private: true, description: null }]),
    '/api/repositories/acme/shop/pulls?page=1': () => page([pull]),
    '/api/repositories/acme/shop/pulls/7': () => Response.json(pullDetail),
    '/api/repositories/acme/shop/pulls/7/analyses': () =>
      Response.json({ id: 'an-1' }, { status: 202 }),
    '/api/analyses/an-1': () => {
      const status = ['queued', 'running'][polls++]
      return Response.json(status ? { ...detail, status, findings: [] } : detail)
    },
  })
  renderAt('/')
  await userEvent.click(await screen.findByRole('link', { name: /acme\/shop/ }))
  await userEvent.click(await screen.findByRole('link', { name: /Fix <b>totals<\/b>/ }))
  expect(await screen.findByText(pullDetail.description)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Analyse this pull request' }))
  expect(await screen.findByText(/Waiting for a worker/)).toBeInTheDocument()
  expect(await screen.findByText(/updates by itself/, {}, { timeout: 4000 })).toBeInTheDocument()
  expect(await screen.findByText('2 findings', {}, { timeout: 4000 })).toBeInTheDocument()
  expect(fetchMock).toHaveBeenCalledWith(
    '/api/repositories/acme/shop/pulls/7/analyses',
    expect.objectContaining({ method: 'POST' }),
  )
}, 15_000)

it('shows findings at their lines and untrusted text as plain text', async () => {
  mockApi(analysed)
  renderAt('/analyses/an-1')
  const diff = await screen.findByRole('region', { name: 'Diff' })
  const table = await within(diff).findByRole('table', { name: 'Changes in app.py' })
  const rows = within(table)
    .getAllByRole('row')
    .map((row) => row.textContent)
  const at = (text: string) => rows.findIndex((row) => row.includes(text))
  expect(at('Unsafe eval')).toBe(at('+eval(x)') + 1)
  // The second finding ends below the diff, so it follows its last visible line.
  expect(at('AI hypothesis')).toBe(at('<script>') + 1)

  const details = screen.getByRole('region', { name: 'Finding' })
  await userEvent.click(within(table).getByRole('button', { name: /AI hypothesis/ }))
  expect(within(details).getByRole('heading', { name: aiFinding.title })).toBeInTheDocument()
  expect(details).toHaveTextContent('Do <i>this</i>.')
  expect(details).toHaveTextContent('It can be wrong')
  expect(document.querySelector('main :is(img, script, i, b)')).toBeNull()
  await userEvent.click(within(table).getByRole('button', { name: /Unsafe eval/ }))
  expect(details).toHaveTextContent('Static analysis from ruff, rule S307.')
})

it('filters findings', async () => {
  mockApi(analysed)
  renderAt('/analyses/an-1')
  await screen.findByRole('table')
  await userEvent.selectOptions(screen.getByLabelText('Severity'), 'high')
  expect(screen.getByText('1 of 2 findings')).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: /AI hypothesis/ })).toBeNull()
  await userEvent.selectOptions(screen.getByLabelText('Source'), 'ai')
  expect(screen.getByText('No finding matches these filters.')).toBeInTheDocument()
  await userEvent.selectOptions(screen.getByLabelText('Severity'), '')
  await userEvent.selectOptions(screen.getByLabelText('Category'), 'bug')
  expect(screen.getByRole('button', { name: /AI hypothesis/ })).toBeInTheDocument()
})

it('lists what was skipped, files without a diff, and exports', async () => {
  mockApi(analysed)
  renderAt('/analyses/an-1')
  const list = await screen.findByRole('region', { name: 'Files' })
  expect(within(list).getByText('Not fully analysed (3)')).toBeInTheDocument()
  expect(within(list).getByText('The language is not supported.')).toBeInTheDocument()
  expect(within(list).getByText('This was not fully analysed.')).toBeInTheDocument()
  expect(screen.getAllByText(/The AI model was not available/)).toHaveLength(2)
  await userEvent.click(await within(list).findByRole('button', { name: 'logo.png' }))
  expect(screen.getByText(/no readable text diff/)).toBeInTheDocument()
  expect(screen.getByRole('link', { name: 'JSON' })).toHaveAttribute(
    'href',
    '/api/analyses/an-1/export?format=json',
  )
})

it('keeps findings readable when GitHub no longer gives the diff', async () => {
  mockApi({
    ...analysed,
    '/api/analyses/an-1/files': () => failed(404, 'github_not_found', 'Not found on GitHub.'),
  })
  renderAt('/analyses/an-1')
  expect(await screen.findByText('Not found on GitHub.')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Line 2: Unsafe eval' }))
  expect(screen.getByRole('region', { name: 'Finding' })).toHaveTextContent('Runs any code.')
})

it('explains why an analysis failed', async () => {
  mockApi({
    ...analysed,
    '/api/analyses/an-1': () =>
      Response.json({ ...detail, status: 'failed', error: 'pull_request_changed' }),
  })
  renderAt('/analyses/an-1')
  expect(await screen.findByText(/got a new commit/)).toBeInTheDocument()
  expect(screen.queryByRole('link', { name: 'JSON' })).toBeNull()
})

it('asks before it deletes', async () => {
  let items = [summary]
  const fetchMock = mockApi({
    ...signedIn,
    '/api/analyses?page=1': () => page(items),
    '/api/analyses/an-1': () => {
      items = []
      return new Response(null, { status: 204 })
    },
  })
  renderAt('/analyses')
  const remove = { name: 'Delete the analysis of acme/shop #7' }
  await userEvent.click(await screen.findByRole('button', remove))
  await userEvent.click(screen.getByRole('button', { name: 'Keep' }))
  expect(fetchMock).not.toHaveBeenCalledWith('/api/analyses/an-1', expect.anything())
  await userEvent.click(screen.getByRole('button', remove))
  await userEvent.click(screen.getByRole('button', { name: 'Delete' }))
  expect(await screen.findByText(/No analyses yet/)).toBeInTheDocument()
  expect(fetchMock).toHaveBeenCalledWith(
    '/api/analyses/an-1',
    expect.objectContaining({ method: 'DELETE' }),
  )
})

it('says when a pull request is already being analysed', async () => {
  mockApi({
    ...signedIn,
    '/api/repositories/acme/shop/pulls/7': () => Response.json(pullDetail),
    '/api/repositories/acme/shop/pulls/7/analyses': () =>
      failed(409, 'analysis_in_progress', 'Already being analysed.'),
  })
  renderAt('/repositories/acme/shop/pulls/7')
  await userEvent.click(await screen.findByRole('button', { name: /Analyse/ }))
  expect(await screen.findByRole('alert')).toHaveTextContent('Already being analysed.')
  expect(screen.getByRole('link', { name: 'Open the analysis history' })).toBeInTheDocument()
})

it('explains a missing installation and offers sign-in when the connection expired', async () => {
  let expired = false
  mockApi({
    ...signedIn,
    '/api/installations': () =>
      expired ? failed(401, 'github_reauth_required', 'Sign in again.') : page([]),
  })
  const { unmount } = renderAt('/')
  expect(await screen.findByText(/not installed on any/)).toBeInTheDocument()
  unmount()
  expired = true
  renderAt('/')
  expect(await screen.findByRole('alert')).toHaveTextContent('Sign in again.')
  expect(screen.getByRole('link', { name: 'Sign in with GitHub' })).toBeInTheDocument()
})

it('moves between pages of results', async () => {
  mockApi({
    ...signedIn,
    '/api/repositories/acme/shop/pulls?page=1': () => page([pull], true),
    '/api/repositories/acme/shop/pulls?page=2': () => page([{ ...pull, number: 8, title: 'Old' }]),
  })
  renderAt('/repositories/acme/shop')
  await userEvent.click(await screen.findByRole('button', { name: 'Next' }))
  expect(await screen.findByText('Old')).toBeInTheDocument()
  await waitFor(() => expect(screen.getByRole('button', { name: 'Next' })).toBeDisabled())
})

it('shows only sign-in to signed-out users', async () => {
  const fetchMock = mockApi({ '/api/auth/me': signedOut })
  renderAt('/analyses/an-1')
  expect(await screen.findByRole('link', { name: 'Sign in with GitHub' })).toBeInTheDocument()
  expect(new Set(fetchMock.mock.calls.map(([path]) => path))).toEqual(new Set(['/api/auth/me']))
})
