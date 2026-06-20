import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import api from '@/lib/api'
import type { KnowledgeBase } from '@/types'

export function useKnowledgeBases() {
  return useQuery<KnowledgeBase[]>({
    queryKey: ['knowledgeBases'],
    queryFn: () => api.get('/v1/knowledge-bases').then(r => r.data),
  })
}

export function useCreateKnowledgeBase() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data: { name: string; description?: string }) =>
      api.post('/v1/knowledge-bases', data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['knowledgeBases'] }),
  })
}

export function useDeleteKnowledgeBase() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api.delete(`/v1/knowledge-bases/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['knowledgeBases'] }),
  })
}
