import { useSearchParams } from 'react-router'
import { useMe, useSignOut } from '../api/auth'

const SIGN_IN_ERRORS = new Map([
  ['sign_in_cancelled', 'Sign-in was cancelled.'],
  ['sign_in_expired', 'The sign-in attempt expired. Try again.'],
  ['github_unavailable', 'GitHub is not responding. Try again shortly.'],
  [
    'github_not_configured',
    'This server has no GitHub App set up. Add its client ID and secret to .env.',
  ],
])

export function AccountPanel() {
  const { data: me, isPending, error } = useMe()
  const signOut = useSignOut()
  const [params] = useSearchParams()
  const authError = params.get('auth_error')
  const problem = signOut.error?.message ?? error?.message

  return (
    <section className="mt-4 rounded-lg border border-line bg-surface p-5">
      <h2 className="font-medium">GitHub account</h2>
      {isPending && <p className="mt-1.5 text-sm text-muted">Checking your account.</p>}
      {problem && (
        <p role="alert" className="mt-1.5 text-sm text-danger">
          {problem}
        </p>
      )}
      {me === null && (
        <>
          {authError && (
            <p role="alert" className="mt-1.5 text-sm text-danger">
              {SIGN_IN_ERRORS.get(authError) ?? 'Sign-in failed. Try again.'}
            </p>
          )}
          <p className="mt-1.5 text-sm text-muted">
            PRISM asks for read-only access and cannot change your repositories.
          </p>
          <a
            href="/api/auth/github/login"
            className="mt-4 inline-block rounded-md bg-ink px-3 py-1.5 text-sm font-medium text-canvas hover:opacity-90"
          >
            Sign in with GitHub
          </a>
        </>
      )}
      {me && (
        <div className="mt-1.5 flex items-center justify-between gap-4 text-sm">
          <p className="text-muted">
            Signed in as <span className="text-ink">{me.login}</span>
          </p>
          <button
            type="button"
            onClick={() => signOut.mutate()}
            disabled={signOut.isPending}
            className="rounded-md border border-line px-3 py-1.5 hover:bg-line disabled:opacity-60"
          >
            Sign out
          </button>
        </div>
      )}
    </section>
  )
}
