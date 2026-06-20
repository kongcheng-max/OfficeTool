import { useQuery } from '@tanstack/react-query'
import api from '@/lib/api'
import type { FeedbackReport } from '@/types'

export function useFeedbackReport(kbId?: string | null) {
  return useQuery<FeedbackReport>({
    queryKey: ['feedback', kbId],
    queryFn: () =>
      api
        .get('/v1/chat/feedback/report', { params: kbId ? { kb_id: kbId } : {} })
        .then(r => r.data),
  })
}
