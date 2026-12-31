import { useState } from 'react'
import { Link, useParams } from 'react-router'
import { repositoryPath, usePullRequests } from '../api/github'
import { ErrorNotice, Loading, Notice, PageHeading, Pager } from '../components/ui'
import { formatDate } from '../text'

export function PullRequestsPage() {
  const { owner = '', repo = '' } = useParams()
  const [page, setPage] = useState(1)
  const { data, error, isPending, refetch } = usePullRequests(owner, repo, page)

  return (
    <div className="max-w-4xl">
      <PageHeading title={`${owner}/${repo}`}>
        Open pull requests, newest activity first.
      </PageHeading>
      {isPending && <Loading what="pull requests" />}
      {error && <ErrorNotice error={error} onRetry={() => void refetch()} />}
      {data && !error && (
        <>
          {data.items.length === 0 ? (
            <Notice>This repository has no open pull requests.</Notice>
          ) : (
            <ul className="divide-y divide-line rounded-lg border border-line bg-surface">
              {data.items.map((pull) => (
                <li key={pull.number}>
                  <Link
                    to={`${repositoryPath(owner, repo)}/pulls/${pull.number}`}
                    className="block px-5 py-3.5 hover:bg-line/50"
                  >
                    <span className="font-medium break-words">{pull.title}</span>
                    <span className="mt-0.5 block text-sm text-muted">
                      #{pull.number} by {pull.author ?? 'a deleted account'}
                      {pull.draft && ', draft'}, updated {formatDate(pull.updated_at)}
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
          <Pager page={page} hasNext={data.has_next} onChange={setPage} />
        </>
      )}
    </div>
  )
}
