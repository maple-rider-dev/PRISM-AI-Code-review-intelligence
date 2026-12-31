/** A failed API call, with a message that is safe to show to the user. */
export class ApiError extends Error {
  constructor(
    message: string,
    readonly code: string,
    readonly status: number,
    readonly requestId: string | null = null,
  ) {
    super(message)
    this.name = 'ApiError'
  }
}

interface ErrorBody {
  error: { code: string; message: string; request_id: string | null }
}

function isErrorBody(body: unknown): body is ErrorBody {
  if (typeof body !== 'object' || body === null || !('error' in body)) return false
  const { error } = body
  return typeof error === 'object' && error !== null && 'message' in error && 'code' in error
}

async function request<T>(path: string, init: RequestInit): Promise<T> {
  let response: Response
  try {
    response = await fetch(`/api${path}`, { ...init, headers: { Accept: 'application/json' } })
  } catch (error) {
    if (init.signal?.aborted) throw error
    throw new ApiError('Could not reach the PRISM server.', 'network_error', 0)
  }

  if (response.status === 204) return undefined as T
  const body: unknown = await response.json().catch(() => null)
  if (response.ok && body !== null) return body as T
  if (isErrorBody(body)) {
    const { message, code, request_id } = body.error
    throw new ApiError(message, code, response.status, request_id)
  }
  // The development proxy answers with an empty 5xx when the API is not running.
  throw new ApiError('The PRISM server is not responding.', 'bad_response', response.status)
}

export function apiGet<T>(path: string, signal?: AbortSignal): Promise<T> {
  return request<T>(path, { signal })
}

export function apiPost<T>(path: string): Promise<T> {
  return request<T>(path, { method: 'POST' })
}

export function apiDelete<T = undefined>(path: string): Promise<T> {
  return request<T>(path, { method: 'DELETE' })
}
