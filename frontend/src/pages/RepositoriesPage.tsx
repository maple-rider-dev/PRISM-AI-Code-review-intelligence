import { useState } from 'react'
import { Link } from 'react-router'
import { repositoryPath, useInstallations, useRepositories } from '../api/github'
import { AccountPanel } from '../components/AccountPanel'
import { ErrorNotice, Loading, Notice, PageHeading, Pager } from '../components/ui'

export function RepositoriesPage() {
  const installations = useInstallations()
  const [chosen, setChosen] = useState<number>()
  const [page, setPage] = useState(1)
  const accounts = installations.data?.items ?? []
  const installation = chosen ?? accounts[0]?.id
  const repositories = useRepositories(installation, page)

  return (
    <div className="max-w-4xl">
      <PageHeading title="Repositories">
        Repositories where the PRISM GitHub App is installed.
      </PageHeading>

      {installations.isPending && <Loading what="your accounts" />}
      {installations.error && (
        <ErrorNotice error={installations.error} onRetry={() => void installations.refetch()} />
      )}
      {installations.data && accounts.length === 0 && (
        <Notice>
          The PRISM GitHub App is not installed on any of your accounts. Install it from the
          app&apos;s page on GitHub, choose the repositories it may read, and reload this page.
        </Notice>
      )}

      {accounts.length > 1 && (
        <label className="mb-4 flex items-center gap-3 text-sm text-muted">
          Account
          <select
            value={installation}
            onChange={(event) => {
              setChosen(Number(event.target.value))
              setPage(1)
            }}
            className="rounded-md border border-line bg-surface px-2 py-1.5 text-ink"
          >
            {accounts.map((item) => (
              <option key={item.id} value={item.id}>
                {item.account ?? 'Unknown account'}
              </option>
            ))}
          </select>
        </label>
      )}

      {installation !== undefined && repositories.isPending && <Loading what="repositories" />}
      {repositories.error && (
        <ErrorNotice error={repositories.error} onRetry={() => void repositories.refetch()} />
      )}
      {repositories.data && !repositories.error && (
        <>
          {repositories.data.items.length === 0 ? (
            <Notice>PRISM has no access to repositories in this account.</Notice>
          ) : (
            <ul className="divide-y divide-line rounded-lg border border-line bg-surface">
              {repositories.data.items.map((item) => (
                <li key={item.id}>
                  <Link
                    to={repositoryPath(item.owner, item.name)}
                    className="block px-5 py-3.5 hover:bg-line/50"
                  >
                    <span className="font-medium break-words">
                      {item.owner}/{item.name}
                    </span>
                    <span className="ml-3 text-xs text-muted">
                      {[item.private ? 'Private' : 'Public', item.language]
                        .filter(Boolean)
                        .join(', ')}
                    </span>
                    {item.description && (
                      <span className="mt-0.5 block truncate text-sm text-muted">
                        {item.description}
                      </span>
                    )}
                  </Link>
                </li>
              ))}
            </ul>
          )}
          <Pager page={page} hasNext={repositories.data.has_next} onChange={setPage} />
        </>
      )}
      <AccountPanel />
    </div>
  )
}
