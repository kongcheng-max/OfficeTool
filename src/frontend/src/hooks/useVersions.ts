import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query'
import api from '@/lib/api'
import type { DocumentVersion, VersionDetail } from '@/types'

export function useDocumentVersions(docId: string) {
  return useQuery<{ versions: DocumentVersion[]; current_version: number }>({
    queryKey: ['versions', docId],
    queryFn: () =>
      api.get(`/v1/documents/${docId}/versions`).then(r => r.data),
    enabled: !!docId,
  })
}

export function useVersionDetail(docId: string, versionId: string | null) {
  return useQuery<VersionDetail>({
    queryKey: ['version-detail', docId, versionId],
    queryFn: () =>
      api.get(`/v1/documents/${docId}/versions/${versionId}`).then(r => r.data),
    enabled: !!docId && !!versionId,
  })
}

export function useRestoreVersion(docId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: (versionId: string) =>
      api.post(`/v1/documents/${docId}/versions/${versionId}/restore`),
    onSuccess: () => qc.invalidateQueries({ queryKey: ['versions', docId] }),
  })
}
