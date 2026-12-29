import { RefreshCw } from 'lucide-react'
import { ApiError } from '../api/client'
import { useReadiness } from '../api/health'
import { AccountPanel } from '../components/AccountPanel'

export function StatusPage() {
  const { isPending, isFetching, error, refetch } = useReadiness()

  const tone = isPending ? 'bg-muted' : error ? 'bg-danger' : 'bg-ok'
  const title = isPending ? 'Checking the server' : error ? 'Server unavailable' : 'Server ready'
  const detail = isPending
    ? 'Contacting the API and database.'
    : error
      ? error.message
      : 'The API is running and can reach its database.'

  return (
    <div className="max-w-xl">
      <h1 className="text-2xl font-semibold tracking-tight">System status</h1>
      <p className="mt-2 text-muted">
        PRISM is in early development. Pull request review is not available yet.
      </p>

      <section className="mt-8 rounded-lg border border-line bg-surface p-5">
        <div className="flex items-start justify-between gap-4">
          <div role="status">
            <p className="flex items-center gap-2.5 font-medium">
              <span className={`size-2 rounded-full ${tone}`} aria-hidden />
              {title}
            </p>
            <p className="mt-1.5 text-sm text-muted">{detail}</p>
          </div>
          <button
            type="button"
            onClick={() => void refetch()}
            disabled={isFetching}
            className="flex items-center gap-2 rounded-md border border-line px-3 py-1.5 text-sm hover:bg-line disabled:opacity-60"
          >
            <RefreshCw className="size-3.5" aria-hidden />
            Check again
          </button>
        </div>
        {error instanceof ApiError && error.requestId && (
          <p className="mt-4 border-t border-line pt-3 font-mono text-xs text-muted">
            Request ID: {error.requestId}
          </p>
        )}
      </section>

      <AccountPanel />
    </div>
  )
}
