import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { expect, it, vi } from 'vitest'
import { routes } from './routes'

function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  render(
    <QueryClientProvider client={client}>
      <RouterProvider router={createMemoryRouter(routes, { initialEntries: [path] })} />
    </QueryClientProvider>,
  )
}

const unavailable = () =>
  Response.json(
    { error: { code: 'database_unavailable', message: 'No database.', request_id: 'req-1' } },
    { status: 503 },
  )

const signedOut = () =>
  Response.json(
    { error: { code: 'not_signed_in', message: 'Sign in to continue.', request_id: null } },
    { status: 401 },
  )
const ready = () => Response.json({ status: 'ok' })
const me = () => Response.json({ login: 'octo', name: 'Octo', avatar_url: null })

/** Answers each API path with its handler. Unlisted paths behave as signed out and ready. */
function mockApi(handlers: Record<string, () => Response | Promise<Response>> = {}) {
  const all = { '/api/health/ready': ready, '/api/auth/me': signedOut, ...handlers }
  const fetchMock = vi.fn(async (path: string) => {
    const handler = (all as Record<string, () => Response | Promise<Response>>)[path]
    if (!handler) throw new Error(`Unexpected request: ${path}`)
    return handler()
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

it('shows a loading state, then a ready server', async () => {
  mockApi()
  renderAt('/')
  expect(screen.getByText('Checking the server')).toBeInTheDocument()
  expect(await screen.findByText('Server ready')).toBeInTheDocument()
})

it('shows the server error and recovers on retry', async () => {
  let up = false
  mockApi({ '/api/health/ready': () => (up ? ready() : unavailable()) })
  renderAt('/')
  expect(await screen.findByText('No database.')).toBeInTheDocument()
  expect(screen.getByText('Request ID: req-1')).toBeInTheDocument()
  up = true
  await userEvent.click(screen.getByRole('button', { name: 'Check again' }))
  expect(await screen.findByText('Server ready')).toBeInTheDocument()
})

it.each([
  ['a network failure', () => Promise.reject(new TypeError('failed')), /Could not reach/],
  ['a non-JSON reply', () => new Response('', { status: 502 }), /not responding/],
])('explains %s', async (_, respond, message) => {
  mockApi({ '/api/health/ready': respond })
  renderAt('/')
  expect(await screen.findByText(message)).toBeInTheDocument()
})

it('offers sign-in when signed out', async () => {
  mockApi()
  renderAt('/')
  const link = await screen.findByRole('link', { name: 'Sign in with GitHub' })
  expect(link).toHaveAttribute('href', '/api/auth/github/login')
})

it('explains a failed sign-in, including codes it does not know', async () => {
  mockApi()
  renderAt('/?auth_error=sign_in_cancelled')
  expect(await screen.findByRole('alert')).toHaveTextContent('Sign-in was cancelled.')
  cleanup()
  renderAt('/?auth_error=<b>x</b>')
  expect(await screen.findByRole('alert')).toHaveTextContent('Sign-in failed. Try again.')
})

it('shows the user and signs out', async () => {
  let signedIn = true
  const fetchMock = mockApi({
    '/api/auth/me': () => (signedIn ? me() : signedOut()),
    '/api/auth/logout': () => {
      signedIn = false
      return new Response(null, { status: 204 })
    },
  })
  renderAt('/')
  expect(await screen.findByText('octo')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Sign out' }))
  expect(await screen.findByRole('link', { name: 'Sign in with GitHub' })).toBeInTheDocument()
  expect(fetchMock).toHaveBeenCalledWith(
    '/api/auth/logout',
    expect.objectContaining({ method: 'POST' }),
  )
})

it('shows a not-found page for unknown addresses', () => {
  mockApi()
  renderAt('/nope')
  expect(screen.getByRole('heading', { name: 'Page not found' })).toBeInTheDocument()
})
