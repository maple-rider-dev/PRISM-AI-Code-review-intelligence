import { Download } from 'lucide-react'
import { Link, useNavigate, useParams } from 'react-router'
import { exportUrl, useAnalysis } from '../api/analyses'
import { repositoryPath } from '../api/github'
import { DeleteAnalysis } from '../components/DeleteAnalysis'
import {
  buttonClass,
  ErrorNotice,
  Loading,
  Notice,
  PageHeading,
  StatusLabel,
} from '../components/ui'
import { Workspace } from '../components/workspace/Workspace'
import { failure, formatDate, skipReason } from '../text'

export function AnalysisPage() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const { data: analysis, error, isPending, refetch } = useAnalysis(id)

  if (isPending) return <Loading what="the analysis" />
  if (!analysis) return <ErrorNotice error={error} onRetry={() => void refetch()} />

  const name = `${analysis.owner}/${analysis.repository} #${analysis.pull_number}`
  const pullPath = `${repositoryPath(analysis.owner, analysis.repository)}/pulls/${analysis.pull_number}`
  const general = analysis.skipped.filter((item) => item.path === '')
  return (
    <div>
      <div className="flex flex-wrap items-start justify-between gap-x-8">
        <PageHeading title={analysis.title}>
          <Link to={pullPath} className="text-accent hover:underline">
            {name}
          </Link>{' '}
          at commit {analysis.head_sha.slice(0, 7)}, started {formatDate(analysis.created_at)}
        </PageHeading>
        <div className="mb-6 flex flex-wrap items-center gap-3">
          <StatusLabel status={analysis.status} />
          {analysis.status === 'succeeded' &&
            (['markdown', 'json'] as const).map((format) => (
              <a key={format} href={exportUrl(id, format)} download className={buttonClass}>
                <Download className="size-3.5" aria-hidden />
                {format === 'json' ? 'JSON' : 'Markdown'}
              </a>
            ))}
          <DeleteAnalysis id={id} name={name} onDeleted={() => void navigate('/analyses')} />
        </div>
      </div>

      {error && (
        <div className="mb-4">
          <ErrorNotice error={error} onRetry={() => void refetch()} />
        </div>
      )}
      {(analysis.status === 'queued' || analysis.status === 'running') && (
        <Notice>
          <p role="status">
            {analysis.status === 'queued'
              ? 'Waiting for a worker to start. If this does not change, check that the PRISM worker is running.'
              : 'Reading the changed files and checking them. This page updates by itself.'}
          </p>
        </Notice>
      )}
      {analysis.status === 'failed' && (
        <Notice>
          <p className="text-danger">{failure(analysis.error)}</p>
          <Link to={pullPath} className="mt-3 inline-block text-accent hover:underline">
            Back to the pull request
          </Link>
        </Notice>
      )}
      {analysis.status === 'succeeded' && (
        <>
          {general.map((item) => (
            <p key={item.reason} className="mb-4 border-l-2 border-warn pl-3 text-sm">
              {skipReason(item.reason)}
            </p>
          ))}
          <Workspace analysis={analysis} />
        </>
      )}
    </div>
  )
}
