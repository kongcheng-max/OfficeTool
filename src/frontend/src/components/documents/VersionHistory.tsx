import { useDocumentVersions, useRestoreVersion } from '@/hooks/useVersions'
import { RotateCcw } from 'lucide-react'

interface VersionHistoryProps {
  documentId: string
}

export default function VersionHistory({ documentId }: VersionHistoryProps) {
  const { data, isLoading } = useDocumentVersions(documentId)
  const restore = useRestoreVersion(documentId)

  return (
    <div className="space-y-2">
      <h4 className="font-medium text-sm text-gray-600">版本历史</h4>
      {isLoading ? (
        <p className="text-sm text-gray-400">加载中...</p>
      ) : (
        <div className="space-y-1">
          {(data?.versions ?? []).map(v => (
            <div
              key={v.id}
              className="flex items-center justify-between text-sm py-1 border-b"
            >
              <div>
                <span className="font-medium">v{v.version_num}</span>
                <span className="text-gray-400 ml-4">
                  {new Date(v.created_at).toLocaleDateString()}
                </span>
                <p className="text-gray-500 text-xs truncate max-w-xs">
                  {v.content_preview}
                </p>
              </div>
              <button
                onClick={() => restore.mutate(v.id)}
                className="text-blue-600 hover:text-blue-800 p-1"
                title="恢复到该版本"
              >
                <RotateCcw size={14} />
              </button>
            </div>
          ))}
          {(!data?.versions || data.versions.length === 0) && (
            <p className="text-gray-400 text-sm">暂无版本记录</p>
          )}
        </div>
      )}
    </div>
  )
}
