import type { ReactNode } from 'react'
import { ApiError } from '../api/client'
import type { Severity, Status } from '../api/analyses'
import { STATUS_TEXT } from '../text'

export const buttonClass =
  'inline-flex items-center gap-2 rounded-md border border-line px-3 py-1.5 text-sm hover:bg-line disabled:opacity-60 disabled:hover:bg-transparent'
export const primaryClass =
  'inline-flex items-center gap-2 rounded-md bg-ink px-3 py-1.5 text-sm font-medium text-canvas hover:opacity-90 disabled:opacity-60'

export function PageHeading({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="mb-6">
      <title>{`${title} · PRISM`}</title>
      <h1 className="text-2xl font-semibold tracking-tight break-words">{title}</h1>
      {children && <div className="mt-2 text-sm text-muted">{children}</div>}
    </div>
  )
}

export function Loading({ what }: { what: string }) {
  return (
    <p role="status" className="py-6 text-sm text-muted">
      Loading {what}.
    </p>
  )
}

export function Notice({ children }: { children: ReactNode }) {
  return (
    <div className="rounded-lg border border-line bg-surface p-5 text-sm text-muted">
      {children}
    </div>
  )
}

export function SignInLink() {
  return (
    <a href="/api/auth/github/login" className={primaryClass}>
      Sign in with GitHub
    </a>
  )
}

export function ErrorNotice({ error, onRetry }: { error: Error; onRetry?: () => void }) {
  const signIn = error instanceof ApiError && error.status === 401
  return (
    <div role="alert" className="rounded-lg border border-line bg-surface p-5 text-sm">
      <p className="text-danger">{error.message}</p>
      {error instanceof ApiError && error.requestId && (
        <p className="mt-1 font-mono text-xs text-muted">Request ID: {error.requestId}</p>
      )}
      {(signIn || onRetry) && (
        <div className="mt-4">
          {signIn ? (
            <SignInLink />
          ) : (
            <button type="button" onClick={onRetry} className={buttonClass}>
              Try again
            </button>
          )}
        </div>
      )}
    </div>
  )
}

export function Pager({
  page,
  hasNext,
  onChange,
}: {
  page: number
  hasNext: boolean
  onChange: (page: number) => void
}) {
  if (page === 1 && !hasNext) return null
  return (
    <nav aria-label="Pages" className="mt-4 flex items-center gap-3 text-sm text-muted">
      <button
        type="button"
        className={buttonClass}
        disabled={page === 1}
        onClick={() => onChange(page - 1)}
      >
        Previous
      </button>
      Page {page}
      <button
        type="button"
        className={buttonClass}
        disabled={!hasNext}
        onClick={() => onChange(page + 1)}
      >
        Next
      </button>
    </nav>
  )
}

const SEVERITY_CLASS: Record<Severity, string> = {
  high: 'text-danger',
  medium: 'text-warn',
  low: 'text-muted',
}

export function SeverityLabel({ severity }: { severity: Severity }) {
  return (
    <span className={`text-xs font-medium capitalize ${SEVERITY_CLASS[severity]}`}>{severity}</span>
  )
}

const STATUS_CLASS: Record<Status, string> = {
  queued: 'bg-muted',
  running: 'bg-accent',
  succeeded: 'bg-ok',
  failed: 'bg-danger',
}

export function StatusLabel({ status }: { status: Status }) {
  return (
    <span className="inline-flex items-center gap-2 text-sm whitespace-nowrap">
      <span className={`size-2 rounded-full ${STATUS_CLASS[status]}`} aria-hidden />
      {STATUS_TEXT[status]}
    </span>
  )
}
