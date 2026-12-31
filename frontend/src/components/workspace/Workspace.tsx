import { type ReactNode, useState } from 'react'
import {
  type Analysis,
  type Category,
  type Finding,
  type Severity,
  type Source,
  useAnalysedFiles,
} from '../../api/analyses'
import { plural, SOURCE_TEXT } from '../../text'
import { ErrorNotice, Loading } from '../ui'
import { DiffView } from './DiffView'
import { FileList } from './FileList'
import { FindingDetails } from './FindingDetails'

const PANELS = ['Files', 'Diff', 'Finding'] as const
type PanelName = (typeof PANELS)[number]

interface Filters {
  severity: Severity | ''
  category: Category | ''
  source: Source | ''
}

const FILTERS: { key: keyof Filters; label: string; options: [string, string][] }[] = [
  {
    key: 'severity',
    label: 'Severity',
    options: [
      ['high', 'High'],
      ['medium', 'Medium'],
      ['low', 'Low'],
    ],
  },
  {
    key: 'category',
    label: 'Category',
    options: [
      ['security', 'Security'],
      ['bug', 'Bug'],
    ],
  },
  { key: 'source', label: 'Source', options: Object.entries(SOURCE_TEXT) },
]

function Panel({
  name,
  active,
  children,
}: {
  name: PanelName
  active: PanelName
  children: ReactNode
}) {
  // Small screens show one panel at a time. Large screens show all three.
  return (
    <section
      aria-label={name}
      className={`${name === active ? '' : 'hidden lg:block'} min-w-0 rounded-lg border border-line bg-surface lg:max-h-[calc(100dvh-7rem)] lg:overflow-y-auto`}
    >
      {children}
    </section>
  )
}

export function Workspace({ analysis }: { analysis: Analysis }) {
  const diff = useAnalysedFiles(analysis.id, true)
  const [filters, setFilters] = useState<Filters>({ severity: '', category: '', source: '' })
  const [path, setPath] = useState<string>()
  const [findingId, setFindingId] = useState<string>()
  const [panel, setPanel] = useState<PanelName>('Files')

  const findings = analysis.findings.filter(
    (item) =>
      (!filters.severity || item.severity === filters.severity) &&
      (!filters.category || item.category === filters.category) &&
      (!filters.source || item.source === filters.source),
  )
  // Findings stay readable even when GitHub no longer provides the diff.
  const paths = new Set([
    ...analysis.findings.map((item) => item.path),
    ...(diff.data?.files ?? []).map((item) => item.path),
  ])
  const selected = findings.find((item) => item.id === findingId)
  const currentPath = path ?? findings[0]?.path ?? [...paths][0]
  const file = diff.data?.files.find((item) => item.path === currentPath)
  const here = findings.filter((item) => item.path === currentPath)

  function selectFile(next: string) {
    setPath(next)
    setFindingId(undefined)
    setPanel('Diff')
  }
  function selectFinding(finding: Finding) {
    setPath(finding.path)
    setFindingId(finding.id)
    setPanel('Finding')
  }

  return (
    <>
      <div className="mb-4 flex flex-wrap items-center gap-x-5 gap-y-3 text-sm">
        <p role="status">
          {findings.length === analysis.findings.length
            ? plural(findings.length, 'finding')
            : `${findings.length} of ${plural(analysis.findings.length, 'finding')}`}
        </p>
        {FILTERS.map(({ key, label, options }) => (
          <label key={key} className="flex items-center gap-2 text-muted">
            {label}
            <select
              value={filters[key]}
              onChange={(event) => setFilters({ ...filters, [key]: event.target.value })}
              className="rounded-md border border-line bg-surface px-2 py-1 text-ink"
            >
              <option value="">All</option>
              {options.map(([value, text]) => (
                <option key={value} value={value}>
                  {text}
                </option>
              ))}
            </select>
          </label>
        ))}
      </div>

      <div role="group" aria-label="Panel" className="mb-3 flex gap-2 lg:hidden">
        {PANELS.map((name) => (
          <button
            key={name}
            type="button"
            aria-pressed={panel === name}
            onClick={() => setPanel(name)}
            className="rounded-md border border-line px-3 py-1.5 text-sm aria-pressed:bg-line"
          >
            {name}
          </button>
        ))}
      </div>

      <div className="grid gap-4 lg:grid-cols-[15rem_minmax(0,1fr)_21rem]">
        <Panel name="Files" active={panel}>
          <FileList
            files={[...paths].map((item) => ({
              path: item,
              findings: findings.filter((finding) => finding.path === item).length,
            }))}
            selected={currentPath}
            onSelect={selectFile}
            skipped={analysis.skipped}
          />
        </Panel>
        <Panel name="Diff" active={panel}>
          {currentPath && (
            <h2 className="border-b border-line px-4 py-2.5 font-mono text-xs break-all">
              {currentPath}
            </h2>
          )}
          {diff.isPending && (
            <div className="px-4">
              <Loading what="the diff" />
            </div>
          )}
          {diff.error && (
            <div className="p-4">
              <ErrorNotice error={diff.error} onRetry={() => void diff.refetch()} />
            </div>
          )}
          {file ? (
            <DiffView
              key={file.path}
              file={file}
              findings={here}
              selected={selected}
              onSelect={selectFinding}
            />
          ) : (
            !diff.isPending && (
              <ul className="p-4">
                {here.map((finding) => (
                  <li key={finding.id}>
                    <button
                      type="button"
                      onClick={() => selectFinding(finding)}
                      className="py-1 text-left text-sm text-accent hover:underline"
                    >
                      Line {finding.start_line}: {finding.title}
                    </button>
                  </li>
                ))}
              </ul>
            )
          )}
        </Panel>
        <Panel name="Finding" active={panel}>
          <div aria-live="polite">
            {selected ? (
              <FindingDetails finding={selected} />
            ) : (
              <p className="p-4 text-sm text-muted">
                {analysis.findings.length === 0
                  ? 'PRISM found nothing in the lines it checked. That does not prove the change is correct.'
                  : findings.length === 0
                    ? 'No finding matches these filters.'
                    : 'Choose a finding in the diff to read about it.'}
              </p>
            )}
          </div>
        </Panel>
      </div>
    </>
  )
}
