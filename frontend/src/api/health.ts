import { useQuery } from '@tanstack/react-query'
import { apiGet } from './client'

export function useReadiness() {
  return useQuery({
    queryKey: ['health', 'ready'],
    queryFn: ({ signal }) => apiGet<{ status: 'ok' }>('/health/ready', signal),
    refetchInterval: 10_000,
  })
}
