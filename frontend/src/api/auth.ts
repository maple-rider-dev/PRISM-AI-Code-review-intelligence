import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ApiError, apiDelete, apiGet, apiPost } from './client'

export interface Me {
  login: string
  name: string | null
  avatar_url: string | null
}

const meKey = ['auth', 'me']

/** The signed-in user, or null when signed out. */
export function useMe() {
  return useQuery({
    queryKey: meKey,
    queryFn: async ({ signal }) => {
      try {
        return await apiGet<Me>('/auth/me', signal)
      } catch (error) {
        if (error instanceof ApiError && error.status === 401) return null
        throw error
      }
    },
  })
}

export function useSignOut() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: () => apiPost<undefined>('/auth/logout'),
    // Drop everything loaded for this user, not only their profile.
    onSuccess: () => client.resetQueries(),
  })
}

/** Deletes the account with all its analyses, and PRISM's access on GitHub. */
export function useDeleteAccount() {
  const client = useQueryClient()
  return useMutation({
    mutationFn: () => apiDelete<{ github_access_revoked: boolean }>('/auth/me'),
    onSuccess: () => client.resetQueries(),
  })
}
