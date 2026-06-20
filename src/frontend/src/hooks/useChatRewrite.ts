import { useMutation } from '@tanstack/react-query'
import api from '@/lib/api'
import type { RewriteRequest, RewriteResult } from '@/types'

export function useChatRewrite() {
  return useMutation<RewriteResult, Error, RewriteRequest>({
    mutationFn: (data: RewriteRequest) =>
      api.post('/v1/chat/rewrite', data).then(r => r.data),
  })
}
