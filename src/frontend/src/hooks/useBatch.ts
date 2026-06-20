import { useQuery, useMutation } from '@tanstack/react-query'
import api from '@/lib/api'
import type { BatchStatus, BatchItemResult, BatchCreateResponse } from '@/types'

export function useBatchStatus(batchId: string | null) {
  return useQuery<BatchStatus>({
    queryKey: ['batch', batchId],
    queryFn: () =>
      api.get(`/v1/batch/${batchId}/status`).then(r => r.data),
    enabled: !!batchId,
    refetchInterval: (query) => {
      const data = query.state.data
      if (
        data &&
        (data.status === 'completed' ||
          data.status === 'failed' ||
          data.status === 'cancelled')
      ) {
        return false
      }
      return 2000
    },
  })
}

export function useBatchResults(batchId: string | null) {
  return useQuery<{ batch_id: string; items: BatchItemResult[] }>({
    queryKey: ['batch-results', batchId],
    queryFn: () =>
      api.get(`/v1/batch/${batchId}/results`).then(r => r.data),
    enabled: !!batchId,
  })
}

export function useBatchImport() {
  return useMutation({
    mutationFn: async ({
      files,
      kbId,
    }: {
      files: File[]
      kbId?: string
    }): Promise<BatchCreateResponse> => {
      const form = new FormData()
      files.forEach(f => form.append('files', f))
      if (kbId) form.append('knowledge_base_id', kbId)
      return api.post('/v1/batch/import', form).then(r => r.data)
    },
  })
}

export function useCancelBatch() {
  return useMutation({
    mutationFn: (batchId: string) => api.delete(`/v1/batch/${batchId}`),
  })
}
