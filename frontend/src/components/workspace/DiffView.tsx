import { Fragment, useState } from 'react'
import type { Finding } from '../../api/analyses'
import type { ChangedFile, DiffLine, Hunk } from '../../api/github'
import { SOURCE_TEXT } from '../../text'
import { buttonClass, SeverityLabel } from '../ui'

// Enough for almost every file, and few enough for the browser to stay fast.
const ROWS_PER_STEP = 1500

const ROW_CLASS = { added: 'bg-added', removed: 'bg-removed', context: '' }
const SIGN = { added: '+', removed: '-', context: ' ' }

/** The hunks cut to a total number of lines. */
function firstRows(hunks: Hunk[], limit: number): Hunk[] {
  const result: Hunk[] = []
  for (const hunk of hunks) {
    if (limit <= 0) break
    result.push({ ...hunk, lines: hunk.lines.slice(0, limit) })
    limit -= hunk.lines.length
  }
  return result
}

/** Places each finding after its last visible line. The key is a line number in the new file. */
function placeFindings(findings: Finding[], lines: DiffLine[]) {
  const visible = new Set(lines.map((line) => line.new_line))
  const byLine = new Map<number, Finding[]>()
  const unplaced: Finding[] = []
  for (const finding of findings) {
    let line = finding.end_line
    while (line >= finding.start_line && !visible.has(line)) line--
    if (line < finding.start_line) unplaced.push(finding)
    else byLine.set(line, [...(byLine.get(line) ?? []), finding])
  }
  return { byLine, unplaced }
}

interface FindingProps {
  selected: Finding | undefined
  onSelect: (finding: Finding) => void
}

function FindingButton({ finding, selected, onSelect }: FindingProps & { finding: Finding }) {
  return (
    <button
      type="button"
      aria-pressed={finding.id === selected?.id}
      onClick={() => onSelect(finding)}
      className="sticky left-3 my-1 flex w-full max-w-[min(42rem,calc(100vw-4rem))] flex-wrap items-baseline gap-x-3 rounded-md border border-line bg-surface px-3 py-2 text-left font-sans text-sm hover:border-muted aria-pressed:border-accent"
    >
      <SeverityLabel severity={finding.severity} />
      <span className="min-w-0 flex-1 break-words">{finding.title}</span>
      <span className="text-xs text-muted">{SOURCE_TEXT[finding.source]}</span>
    </button>
  )
}

export function DiffView({
  file,
  findings,
  selected,
  onSelect,
}: FindingProps & { file: ChangedFile; findings: Finding[] }) {
  const [limit, setLimit] = useState(ROWS_PER_STEP)
  const all = file.hunks.flatMap((hunk) => hunk.lines)
  const { byLine, unplaced } = placeFindings(findings, all)
  const isSelected = (line: DiffLine) =>
    selected?.path === file.path &&
    line.new_line !== null &&
    line.new_line >= selected.start_line &&
    line.new_line <= selected.end_line

  return (
    <>
      {file.diff_status !== 'parsed' && (
        <p className="p-4 text-sm text-muted">
          GitHub gave no readable text diff for this file. It may be binary, too large or only
          renamed.
        </p>
      )}
      {unplaced.length > 0 && (
        <div className="px-4 py-2">
          {unplaced.map((finding) => (
            <FindingButton key={finding.id} {...{ finding, selected, onSelect }} />
          ))}
        </div>
      )}
      <div className="overflow-x-auto">
        <table className="w-full border-collapse font-mono text-xs leading-5">
          <caption className="sr-only">Changes in {file.path}</caption>
          <thead className="sr-only">
            <tr>
              <th scope="col">Old line</th>
              <th scope="col">New line</th>
              <th scope="col">Code</th>
            </tr>
          </thead>
          <tbody>
            {firstRows(file.hunks, limit).map((hunk, index) => {
              return (
                <Fragment key={index}>
                  <tr className="border-y border-line text-muted">
                    <td colSpan={3} className="px-4 py-1 whitespace-pre">
                      Line {hunk.new_start} {hunk.section}
                    </td>
                  </tr>
                  {hunk.lines.map((line, row) => {
                    const here = line.new_line === null ? undefined : byLine.get(line.new_line)
                    return (
                      <Fragment key={row}>
                        <tr className={ROW_CLASS[line.kind]}>
                          <td className="w-12 px-2 text-right text-muted select-none">
                            {line.old_line}
                          </td>
                          <td className="w-12 px-2 text-right text-muted select-none">
                            {line.new_line}
                          </td>
                          <td
                            className={`border-l-2 pr-4 whitespace-pre ${isSelected(line) ? 'border-accent' : 'border-transparent'}`}
                          >
                            <span className="inline-block w-5 text-center text-muted select-none">
                              {SIGN[line.kind]}
                            </span>
                            {line.content}
                          </td>
                        </tr>
                        {here && (
                          <tr>
                            <td colSpan={3} className="px-3 sm:pl-27">
                              {here.map((finding) => (
                                <FindingButton
                                  key={finding.id}
                                  {...{ finding, selected, onSelect }}
                                />
                              ))}
                            </td>
                          </tr>
                        )}
                      </Fragment>
                    )
                  })}
                </Fragment>
              )
            })}
          </tbody>
        </table>
      </div>
      {all.length > limit && (
        <div className="p-4">
          <button
            type="button"
            className={buttonClass}
            onClick={() => setLimit(limit + ROWS_PER_STEP)}
          >
            Show more lines ({all.length - limit} left)
          </button>
        </div>
      )}
    </>
  )
}
