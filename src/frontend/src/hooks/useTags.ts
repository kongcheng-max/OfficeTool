import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import api from '@/lib/api'
import type { Tag } from '@/types'

export function useTags(search?: string) {
  return useQuery<Tag[]>({
    queryKey: ['tags', search],
    queryFn: () =>
      api.get('/v1/tags', { params: search ? { search } : {} }).then(r => r.data),
  })
}

export function useCreateTag() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (data: { name: string; color?: string }) =>
      api.post('/v1/tags', data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['tags'] }),
  })
}

export function useUpdateTag() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: ({ id, ...data }: { id: string; name?: string; color?: string }) =>
      api.put(`/v1/tags/${id}`, data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['tags'] }),
  })
}

export function useDeleteTag() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (id: string) => api.delete(`/v1/tags/${id}`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['tags'] }),
  })
}

export function useDocumentTags(docId: string) {
  return useQuery<Tag[]>({
    queryKey: ['document-tags', docId],
    queryFn: () =>
      api.get(`/v1/documents/${docId}/tags`).then(r => r.data.tags),
    enabled: !!docId,
  })
}

export function useUpdateDocumentTags(docId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (tagIds: string[]) =>
      api.put(`/v1/documents/${docId}/tags`, { tag_ids: tagIds }),
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ['document-tags', docId] })
      qc.invalidateQueries({ queryKey: ['tags'] })
    },
  })
}
