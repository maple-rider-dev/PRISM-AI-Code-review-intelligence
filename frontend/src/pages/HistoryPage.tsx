import { useState } from 'react'
import { Link } from 'react-router'
import { useAnalyses } from '../api/analyses'
import { DeleteAnalysis } from '../components/DeleteAnalysis'
import { ErrorNotice, Loading, Notice, PageHeading, Pager, StatusLabel } from '../components/ui'
import { formatDate } from '../text'

export function HistoryPage() {
  const [page, setPage] = useState(1)
  const { data, error, isPending, refetch } = useAnalyses(page)

  return (
    <div className="max-w-4xl">
      <PageHeading title="Analysis history">Only you can see your analyses.</PageHeading>
      {isPending && <Loading what="your analyses" />}
      {error && <ErrorNotice error={error} onRetry={() => void refetch()} />}
      {data && !error && (
        <>
          {data.items.length === 0 ? (
            <Notice>
              {page === 1 ? 'No analyses yet. ' : 'Nothing on this page. '}
              <Link to="/" className="text-accent hover:underline">
                Choose a repository
              </Link>{' '}
              to start one.
            </Notice>
          ) : (
            <ul className="divide-y divide-line rounded-lg border border-line bg-surface">
              {data.items.map((item) => {
                const name = `${item.owner}/${item.repository} #${item.pull_number}`
                return (
                  <li
                    key={item.id}
                    className="flex flex-wrap items-center gap-x-5 gap-y-2 px-5 py-3.5"
                  >
                    <div className="min-w-0 flex-1 basis-64">
                      <Link
                        to={`/analyses/${item.id}`}
                        className="font-medium break-words hover:underline"
                      >
                        {item.title}
                      </Link>
                      <p className="mt-0.5 text-sm break-words text-muted">
                        {name} at {item.head_sha.slice(0, 7)}, {formatDate(item.created_at)}
                      </p>
                    </div>
                    <StatusLabel status={item.status} />
                    <DeleteAnalysis id={item.id} name={name} />
                  </li>
                )
              })}
            </ul>
          )}
          <Pager page={page} hasNext={data.has_next} onChange={setPage} />
        </>
      )}
    </div>
  )
}
