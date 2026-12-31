import { cleanup, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import { me, mockApi, ready, renderAt, signedOut, unavailable } from './test/api'

it('shows a loading state, then a ready server', async () => {
  mockApi()
  renderAt('/status')
  expect(screen.getByText('Checking the server')).toBeInTheDocument()
  expect(await screen.findByText('Server ready')).toBeInTheDocument()
})

it('shows the server error and recovers on retry', async () => {
  let up = false
  mockApi({ '/api/health/ready': () => (up ? ready() : unavailable()) })
  renderAt('/status')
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
  renderAt('/status')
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
    '/api/installations': () => Response.json({ items: [], page: 1, has_next: false }),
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

it.each([
  [true, null],
  [false, /did not confirm/],
])('deletes the account after confirmation (revoked: %s)', async (revoked, message) => {
  let exists = true
  const fetchMock = mockApi({
    '/api/auth/me': (method) => {
      if (method === 'DELETE') {
        exists = false
        return Response.json({ github_access_revoked: revoked })
      }
      return exists ? me() : signedOut()
    },
    '/api/installations': () => Response.json({ items: [], page: 1, has_next: false }),
  })
  renderAt('/')
  await userEvent.click(await screen.findByRole('button', { name: 'Delete account' }))
  expect(fetchMock).not.toHaveBeenCalledWith(
    '/api/auth/me',
    expect.objectContaining({ method: 'DELETE' }),
  )
  await userEvent.click(screen.getByRole('button', { name: 'Delete' }))
  expect(await screen.findByRole('link', { name: 'Sign in with GitHub' })).toBeInTheDocument()
  expect(fetchMock).toHaveBeenCalledWith(
    '/api/auth/me',
    expect.objectContaining({ method: 'DELETE' }),
  )
  if (message) expect(await screen.findByRole('alert')).toHaveTextContent(message)
  else expect(screen.queryByRole('alert')).toBeNull()
})

it('shows a not-found page for unknown addresses', () => {
  mockApi()
  renderAt('/nope')
  expect(screen.getByRole('heading', { name: 'Page not found' })).toBeInTheDocument()
})
