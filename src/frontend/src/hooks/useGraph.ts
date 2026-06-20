import { useQuery } from '@tanstack/react-query'
import api from '@/lib/api'
import type { GraphSearchResponse, DocumentEntities } from '@/types'

export function useGraphSearch(query: string, topK: number = 5) {
  return useQuery<GraphSearchResponse>({
    queryKey: ['graph-search', query, topK],
    queryFn: () =>
      api.get('/v1/graph/search', { params: { q: query, top_k: topK } }).then(r => r.data),
    enabled: query.length >= 2,
  })
}

export function useDocumentEntities(docId: string | null) {
  return useQuery<DocumentEntities>({
    queryKey: ['document-entities', docId],
    queryFn: () => api.get(`/v1/graph/documents/${docId}/entities`).then(r => r.data),
    enabled: !!docId,
  })
}
