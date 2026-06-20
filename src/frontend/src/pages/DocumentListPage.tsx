import { useDocuments, useDeleteDocument } from '@/hooks/useDocuments'
import TagSelector from '@/components/tags/TagSelector'
import { FileText, Trash2 } from 'lucide-react'

const STATUS_LABELS: Record<string, string> = {
  pending: '待处理', processing: '解析中', completed: '已完成', failed: '失败',
}

export default function DocumentListPage() {
  const { data: docs, isLoading } = useDocuments()
  const del = useDeleteDocument()

  if (isLoading) return <div className="text-gray-500">加载中...</div>

  return (
    <div>
      <h1 className="text-2xl font-bold mb-6">文档列表</h1>
      <div className="grid gap-3">
        {docs?.map(doc => (
          <div key={doc.id} className="p-4 bg-white rounded-lg border space-y-2">
            <div className="flex items-center gap-4">
              <FileText className="text-blue-500" size={24} />
              <div className="flex-1 min-w-0">
                <p className="font-medium truncate">{doc.filename}</p>
                <p className="text-sm text-gray-500">
                  {(doc.file_size / 1024).toFixed(1)} KB · {doc.file_type}
                </p>
              </div>
              <span className={`px-2 py-1 rounded text-xs font-medium ${
                doc.status === 'completed' ? 'bg-green-100 text-green-700' :
                doc.status === 'failed' ? 'bg-red-100 text-red-700' :
                doc.status === 'processing' ? 'bg-blue-100 text-blue-700' : 'bg-gray-100 text-gray-600'
              }`}>
                {STATUS_LABELS[doc.status] || doc.status}
              </span>
              {doc.status === 'completed' && doc.progress > 0 && (
                <div className="w-20 bg-gray-200 rounded-full h-2">
                  <div className="bg-green-500 h-2 rounded-full" style={{ width: `${doc.progress}%` }} />
                </div>
              )}
              <button onClick={() => del.mutate(doc.id)} className="text-gray-400 hover:text-red-500">
                <Trash2 size={18} />
              </button>
            </div>
            {doc.status === 'completed' && (
              <div className="pl-10">
                <TagSelector documentId={doc.id} />
              </div>
            )}
          </div>
        ))}
        {docs?.length === 0 && <p className="text-gray-400 text-center py-8">暂无文档，请上传</p>}
      </div>
    </div>
  )
}
