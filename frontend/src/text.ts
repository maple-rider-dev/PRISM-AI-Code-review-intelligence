import type { Source, Status } from './api/analyses'

/** Wording for codes sent by the API. Unknown codes get a general sentence. */

const SKIP_REASONS = new Map([
  ['ai_disabled', 'AI review is turned off on this server.'],
  ['ai_invalid_answer', 'The AI model gave an unusable answer for part of this file.'],
  ['ai_limit', 'The AI review limit was reached, so part of this was not reviewed by AI.'],
  [
    'ai_unavailable',
    'The AI model was not available, so AI review is missing or incomplete. Static analysis ran as usual.',
  ],
  ['content_does_not_match_diff', 'The file does not match its diff.'],
  ['malformed_diff', "GitHub's diff could not be read."],
  ['no_text_diff', 'GitHub gave no text diff.'],
  ['not_utf8', 'The file is not UTF-8 text.'],
  ['ruff_failed', 'Ruff could not check this file.'],
  ['semgrep_failed', 'Semgrep could not run, so some checks are missing.'],
  ['semgrep_incomplete', 'Semgrep could not read all of this file.'],
  ['syntax_error', 'Syntax errors stopped some checks.'],
  ['too_large', 'The file is too large.'],
  ['too_many_files', 'This pull request has more files than PRISM reads.'],
  ['too_many_findings', 'Only the first findings are listed.'],
  ['unsupported_characters', 'The file has unsupported characters.'],
  ['unsupported_language', 'The language is not supported.'],
])

export function skipReason(code: string): string {
  return SKIP_REASONS.get(code) ?? 'This was not fully analysed.'
}

const FAILURES = new Map([
  [
    'pull_request_changed',
    'The pull request got a new commit during the analysis. Start a new analysis.',
  ],
  [
    'github_reauth_required',
    'Your GitHub connection expired. Sign in again, then start a new one.',
  ],
  ['github_rate_limited', "GitHub's request limit was reached. Try again later."],
  ['github_forbidden', 'GitHub does not allow access to this repository.'],
  ['github_not_found', 'The pull request was not found, or PRISM has no access to it.'],
  ['github_unavailable', 'GitHub did not respond. Try again shortly.'],
  ['WorkerLost', 'The worker stopped several times during this analysis.'],
])

export function failure(code: string | null): string {
  return FAILURES.get(code ?? '') ?? 'An unexpected problem stopped the analysis.'
}

export const STATUS_TEXT: Record<Status, string> = {
  queued: 'Waiting',
  running: 'Running',
  succeeded: 'Finished',
  failed: 'Failed',
}

export const SOURCE_TEXT: Record<Source, string> = {
  static: 'Static analysis',
  ai: 'AI hypothesis',
}

export function formatDate(value: string): string {
  return new Date(value).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' })
}

export function plural(count: number, word: string): string {
  return `${count} ${word}${count === 1 ? '' : 's'}`
}
