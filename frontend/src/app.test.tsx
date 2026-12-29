import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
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

it('shows a loading state, then a ready server', async () => {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json({ status: 'ok' })))
  renderAt('/')
  expect(screen.getByText('Checking the server')).toBeInTheDocument()
  expect(await screen.findByText('Server ready')).toBeInTheDocument()
})

it('shows the server error and recovers on retry', async () => {
  const fetchMock = vi
    .fn()
    .mockResolvedValueOnce(unavailable())
    .mockResolvedValueOnce(Response.json({ status: 'ok' }))
  vi.stubGlobal('fetch', fetchMock)
  renderAt('/')
  expect(await screen.findByText('No database.')).toBeInTheDocument()
  expect(screen.getByText('Request ID: req-1')).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Check again' }))
  expect(await screen.findByText('Server ready')).toBeInTheDocument()
})

it.each([
  ['a network failure', () => Promise.reject(new TypeError('failed')), /Could not reach/],
  ['a non-JSON reply', () => Promise.resolve(new Response('', { status: 502 })), /not responding/],
])('explains %s', async (_, respond, message) => {
  vi.stubGlobal('fetch', vi.fn(respond))
  renderAt('/')
  expect(await screen.findByText(message)).toBeInTheDocument()
})

it('shows a not-found page for unknown addresses', () => {
  renderAt('/nope')
  expect(screen.getByRole('heading', { name: 'Page not found' })).toBeInTheDocument()
})
