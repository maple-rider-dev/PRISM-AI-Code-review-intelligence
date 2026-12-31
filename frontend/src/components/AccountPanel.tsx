import { useNavigate, useSearchParams } from 'react-router'
import { useDeleteAccount, useMe, useSignOut } from '../api/auth'
import { ConfirmDelete } from './ConfirmDelete'

const SIGN_IN_ERRORS = new Map([
  [
    'access_not_revoked',
    'Your account was deleted, but GitHub did not confirm that access was removed. Remove PRISM in your GitHub settings, under Applications.',
  ],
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
  const deleteAccount = useDeleteAccount()
  const navigate = useNavigate()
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
        <div className="mt-1.5 flex flex-wrap items-center gap-3 text-sm">
          <p className="mr-auto text-muted">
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
          <ConfirmDelete
            label="Delete account"
            question="Delete your PRISM account, all analyses and PRISM's access on GitHub?"
            pending={deleteAccount.isPending}
            error={deleteAccount.error}
            onConfirm={() =>
              deleteAccount.mutate(undefined, {
                // GitHub may be unreachable. PRISM's own data is deleted either way.
                onSuccess: ({ github_access_revoked: revoked }) =>
                  void navigate(revoked ? '/' : '/?auth_error=access_not_revoked'),
              })
            }
          />
        </div>
      )}
    </section>
  )
}
