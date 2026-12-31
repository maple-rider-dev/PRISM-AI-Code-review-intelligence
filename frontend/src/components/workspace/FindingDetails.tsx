import type { Finding } from '../../api/analyses'
import { SOURCE_TEXT } from '../../text'
import { SeverityLabel } from '../ui'

export function FindingDetails({ finding }: { finding: Finding }) {
  const lines =
    finding.start_line === finding.end_line
      ? `line ${finding.start_line}`
      : `lines ${finding.start_line} to ${finding.end_line}`
  return (
    <div className="space-y-4 p-4 text-sm">
      <div>
        <h3 className="font-medium break-words">{finding.title}</h3>
        <p className="mt-1 text-muted">
          <SeverityLabel severity={finding.severity} /> {finding.category}
        </p>
        <p className="mt-1 font-mono text-xs break-all text-muted">
          {finding.path}, {lines}
        </p>
      </div>
      <pre className="overflow-x-auto rounded-md border border-line bg-canvas p-3 font-mono text-xs">
        {finding.evidence}
      </pre>
      <p className="break-words whitespace-pre-wrap">{finding.explanation}</p>
      {finding.suggestion && (
        <div>
          <h4 className="text-muted">Suggested fix</h4>
          <p className="mt-1 break-words whitespace-pre-wrap">{finding.suggestion}</p>
        </div>
      )}
      <p className="border-t border-line pt-3 text-xs text-muted">
        {SOURCE_TEXT[finding.source]} from {finding.reporter}
        {finding.rule && `, rule ${finding.rule}`}.
        {finding.source === 'ai' && ' It can be wrong, so check it before you act on it.'}
      </p>
    </div>
  )
}
