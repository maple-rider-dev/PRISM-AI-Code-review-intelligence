import { Play } from 'lucide-react'
import { Link, useNavigate, useParams } from 'react-router'
import { useStartAnalysis } from '../api/analyses'
import { ApiError } from '../api/client'
import { repositoryPath, usePullRequest } from '../api/github'
import { ErrorNotice, Loading, PageHeading, primaryClass } from '../components/ui'
import { plural } from '../text'

const REVIEW_TEXT = {
  approved: 'Approved',
  changes_requested: 'Changes requested',
  pending: 'No decision yet',
}

export function PullRequestPage() {
  const { owner = '', repo = '', number = '' } = useParams()
  const navigate = useNavigate()
  const { data: pull, error, isPending, refetch } = usePullRequest(owner, repo, number)
  const start = useStartAnalysis(owner, repo, number)

  if (isPending) return <Loading what="the pull request" />
  if (error) return <ErrorNotice error={error} onRetry={() => void refetch()} />

  const facts = [
    ['Branches', `${pull.head_ref} into ${pull.base_ref}`],
    ['Changes', `${plural(pull.changed_files, 'file')}, +${pull.additions} −${pull.deletions}`],
    ['Commits', `${pull.commits}, newest ${pull.head_sha.slice(0, 7)}`],
    ['Review on GitHub', REVIEW_TEXT[pull.review_status]],
  ]
  return (
    <div className="max-w-4xl">
      <PageHeading title={pull.title}>
        <Link to={repositoryPath(owner, repo)} className="text-accent hover:underline">
          {owner}/{repo}
        </Link>{' '}
        #{pull.number} by {pull.author ?? 'a deleted account'},{' '}
        {pull.merged ? 'merged' : pull.state}
      </PageHeading>

      <button
        type="button"
        className={primaryClass}
        disabled={start.isPending}
        onClick={() =>
          start.mutate(undefined, { onSuccess: ({ id }) => void navigate(`/analyses/${id}`) })
        }
      >
        <Play className="size-3.5" aria-hidden />
        {start.isPending ? 'Starting' : 'Analyse this pull request'}
      </button>
      {start.error && (
        <div className="mt-4">
          <ErrorNotice error={start.error} />
          {start.error instanceof ApiError && start.error.code === 'analysis_in_progress' && (
            <Link to="/analyses" className="mt-3 inline-block text-sm text-accent hover:underline">
              Open the analysis history
            </Link>
          )}
        </div>
      )}

      <dl className="mt-8 grid gap-x-8 gap-y-3 rounded-lg border border-line bg-surface p-5 text-sm sm:grid-cols-2">
        {facts.map(([name, value]) => (
          <div key={name}>
            <dt className="text-muted">{name}</dt>
            <dd className="mt-0.5 break-words">{value}</dd>
          </div>
        ))}
      </dl>
      {pull.description && (
        <section className="mt-4 rounded-lg border border-line bg-surface p-5">
          <h2 className="text-sm text-muted">Description</h2>
          <p className="mt-2 text-sm break-words whitespace-pre-wrap">{pull.description}</p>
        </section>
      )}
    </div>
  )
}
