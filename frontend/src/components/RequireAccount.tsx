import { Outlet } from 'react-router'
import { useMe } from '../api/auth'
import { AccountPanel } from './AccountPanel'
import { ErrorNotice, Loading, PageHeading } from './ui'

/** Shows the page only to signed-in users, and sign-in to everyone else. */
export function RequireAccount() {
  const { data: me, error, refetch } = useMe()
  if (me) return <Outlet />
  if (error) return <ErrorNotice error={error} onRetry={() => void refetch()} />
  if (me === undefined) return <Loading what="your account" />
  return (
    <div className="max-w-xl">
      <PageHeading title="Review pull requests with PRISM">
        PRISM checks the lines a pull request adds and points out possible bugs and security risks.
        It does not find every problem, and its AI findings are hypotheses to check.
      </PageHeading>
      <AccountPanel />
    </div>
  )
}
