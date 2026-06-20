import { useQuery } from '@tanstack/react-query'
import api from '@/lib/api'
import type { DashboardStats } from '@/types'

export function useDashboardStats(kbId?: string | null) {
  return useQuery<DashboardStats>({
    queryKey: ['dashboard', kbId],
    queryFn: () =>
      api
        .get('/v1/dashboard/stats', { params: kbId ? { kb_id: kbId } : {} })
        .then(r => r.data),
    refetchInterval: 30_000,
  })
}
