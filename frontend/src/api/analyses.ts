import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { apiDelete, apiGet, apiPost } from './client'
import { type ChangedFiles, type Page, repositoryPath } from './github'

export type Status = 'queued' | 'running' | 'succeeded' | 'failed'
export type Severity = 'high' | 'medium' | 'low'
export type Category = 'security' | 'bug'
export type Source = 'static' | 'ai'

export interface AnalysisSummary {
  id: string
  owner: string
  repository: string
  pull_number: number
  title: string
  head_sha: string
  status: Status
  error: string | null
  created_at: string
}

export interface Finding {
  id: string
  source: Source
  reporter: string
  rule: string | null
  category: Category
  severity: Severity
  path: string
  start_line: number
  end_line: number
  evidence: string
  title: string
  explanation: string
  suggestion: string | null
}

export interface Skipped {
  path: string
  reason: string
}

export interface Analysis extends AnalysisSummary {
  findings: Finding[]
  skipped: Skipped[]
}

const POLL_MS = 2000
const isUnfinished = (status: Status | undefined) => status === 'queued' || status === 'running'
const analysisPath = (id: string) => `/analyses/${encodeURIComponent(id)}`

export function useAnalyses(page: number) {
  return useQuery({
    queryKey: ['analyses', page],
    queryFn: ({ signal }) => apiGet<Page<AnalysisSummary>>(`/analyses?page=${page}`, signal),
    placeholderData: keepPreviousData,
    refetchInterval: ({ state }) =>
      state.data?.items.some((item) => isUnfinished(item.status)) ? POLL_MS : false,
  })
}

export function useAnalysis(id: string) {
  return useQuery({
    queryKey: ['analysis', id],
    queryFn: ({ signal }) => apiGet<Analysis>(analysisPath(id), signal),
    refetchInterval: ({ state }) => (isUnfinished(state.data?.status) ? POLL_MS : false),
  })
}

/** The diff between the analysed commits. It cannot change, so it is loaded once. */
export function useAnalysedFiles(id: string, enabled: boolean) {
  return useQuery({
    queryKey: ['analysis-files', id],
    queryFn: ({ signal }) => apiGet<ChangedFiles>(`${analysisPath(id)}/files`, signal),
    enabled,
    staleTime: Infinity,
  })
}

export function useStartAnalysis(owner: string, repo: string, number: string) {
  const client = useQueryClient()
  return useMutation({
    mutationFn: () =>
      apiPost<{ id: string }>(
        `${repositoryPath(owner, repo)}/pulls/${encodeURIComponent(number)}/analyses`,
      ),
    onSuccess: () => client.invalidateQueries({ queryKey: ['analyses'] }),
  })
}

export function useDeleteAnalysis() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => apiDelete(analysisPath(id)),
    onSuccess: async (_, id) => {
      client.removeQueries({ queryKey: ['analysis', id] })
      client.removeQueries({ queryKey: ['analysis-files', id] })
      await client.invalidateQueries({ queryKey: ['analyses'] })
    },
  })
}

export function exportUrl(id: string, format: 'json' | 'markdown'): string {
  return `/api${analysisPath(id)}/export?format=${format}`
}
