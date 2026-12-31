import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { vi } from 'vitest'
import { routes } from '../routes'

export function renderAt(path: string) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <RouterProvider router={createMemoryRouter(routes, { initialEntries: [path] })} />
    </QueryClientProvider>,
  )
}

export const unavailable = () =>
  Response.json(
    { error: { code: 'database_unavailable', message: 'No database.', request_id: 'req-1' } },
    { status: 503 },
  )

export const signedOut = () =>
  Response.json(
    { error: { code: 'not_signed_in', message: 'Sign in to continue.', request_id: null } },
    { status: 401 },
  )
export const ready = () => Response.json({ status: 'ok' })
export const me = () => Response.json({ login: 'octo', name: 'Octo', avatar_url: null })

type Handler = (method: string) => Response | Promise<Response>

/** Answers each API path with its handler. Unlisted paths behave as signed out and ready. */
export function mockApi(handlers: Record<string, Handler> = {}) {
  const all = { '/api/health/ready': ready, '/api/auth/me': signedOut, ...handlers }
  const fetchMock = vi.fn(async (path: string, init?: RequestInit) => {
    const handler = (all as Record<string, Handler>)[path]
    if (!handler) throw new Error(`Unexpected request: ${path}`)
    return handler(init?.method ?? 'GET')
  })
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}
