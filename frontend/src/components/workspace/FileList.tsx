import type { Skipped } from '../../api/analyses'
import { skipReason } from '../../text'

export interface FileEntry {
  path: string
  findings: number
}

export function FileList({
  files,
  selected,
  onSelect,
  skipped,
}: {
  files: FileEntry[]
  selected: string | undefined
  onSelect: (path: string) => void
  skipped: Skipped[]
}) {
  return (
    <>
      <ul>
        {files.map((file) => (
          <li key={file.path}>
            <button
              type="button"
              aria-current={file.path === selected}
              onClick={() => onSelect(file.path)}
              className="flex w-full items-baseline justify-between gap-3 px-4 py-2 text-left font-mono text-xs hover:bg-line/50 aria-[current=true]:bg-line"
            >
              <span className="min-w-0 break-all">{file.path}</span>
              {file.findings > 0 && (
                <span className="text-warn" aria-label={`${file.findings} findings`}>
                  {file.findings}
                </span>
              )}
            </button>
          </li>
        ))}
      </ul>
      {files.length === 0 && <p className="px-4 py-3 text-sm text-muted">No files to show.</p>}
      {skipped.length > 0 && (
        <details className="border-t border-line px-4 py-3 text-sm">
          <summary className="cursor-pointer text-muted">
            Not fully analysed ({skipped.length})
          </summary>
          <ul className="mt-2 space-y-2">
            {skipped.map((item, index) => (
              <li key={index} className="text-xs">
                <span className="font-mono break-all">{item.path || 'Whole pull request'}</span>
                <span className="block text-muted">{skipReason(item.reason)}</span>
              </li>
            ))}
          </ul>
        </details>
      )}
    </>
  )
}
