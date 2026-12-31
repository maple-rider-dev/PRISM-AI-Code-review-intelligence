import { keepPreviousData, useQuery } from '@tanstack/react-query'
import { apiGet } from './client'

export interface Page<T> {
  items: T[]
  page: number
  has_next: boolean
}

export interface Installation {
  id: number
  account: string | null
}

export interface Repository {
  id: number
  owner: string
  name: string
  private: boolean
  description: string | null
  language: string | null
}

export interface PullRequestSummary {
  number: number
  title: string
  state: 'open' | 'closed'
  draft: boolean
  author: string | null
  base_ref: string
  head_ref: string
  head_sha: string
  updated_at: string
}

export interface PullRequest extends PullRequestSummary {
  description: string | null
  merged: boolean
  commits: number
  additions: number
  deletions: number
  changed_files: number
  review_status: 'approved' | 'changes_requested' | 'pending'
}

export interface DiffLine {
  kind: 'context' | 'added' | 'removed'
  old_line: number | null
  new_line: number | null
  content: string
}

export interface Hunk {
  old_start: number
  new_start: number
  section: string
  lines: DiffLine[]
}

export interface ChangedFile {
  path: string
  previous_path: string | null
  status: string
  additions: number
  deletions: number
  diff_status: 'parsed' | 'unavailable' | 'malformed'
  hunks: Hunk[]
}

export interface ChangedFiles {
  files: ChangedFile[]
  truncated: boolean
}

export function repositoryPath(owner: string, name: string): string {
  return `/repositories/${encodeURIComponent(owner)}/${encodeURIComponent(name)}`
}

export function useInstallations() {
  return useQuery({
    queryKey: ['installations'],
    queryFn: ({ signal }) => apiGet<Page<Installation>>('/installations', signal),
  })
}

export function useRepositories(installation: number | undefined, page: number) {
  return useQuery({
    queryKey: ['repositories', installation, page],
    queryFn: ({ signal }) =>
      apiGet<Page<Repository>>(`/installations/${installation}/repositories?page=${page}`, signal),
    enabled: installation !== undefined,
    placeholderData: keepPreviousData,
  })
}

export function usePullRequests(owner: string, repo: string, page: number) {
  return useQuery({
    queryKey: ['pulls', owner, repo, page],
    queryFn: ({ signal }) =>
      apiGet<Page<PullRequestSummary>>(`${repositoryPath(owner, repo)}/pulls?page=${page}`, signal),
    placeholderData: keepPreviousData,
  })
}

export function usePullRequest(owner: string, repo: string, number: string) {
  return useQuery({
    queryKey: ['pull', owner, repo, number],
    queryFn: ({ signal }) =>
      apiGet<PullRequest>(
        `${repositoryPath(owner, repo)}/pulls/${encodeURIComponent(number)}`,
        signal,
      ),
  })
}
