import { useParams, useNavigate } from 'react-router-dom'
import { ArrowLeft } from 'lucide-react'
import { useDocumentEntities } from '@/hooks/useGraph'
import DocumentEntitiesPanel from '@/components/graph/DocumentEntities'

export default function DocumentGraphPage() {
  const { id } = useParams<{ id: string }>()
  const navigate = useNavigate()
  const { data, isLoading } = useDocumentEntities(id ?? null)

  return (
    <div className="space-y-4">
      <div className="flex items-center gap-4">
        <button
          onClick={() => navigate(-1)}
          aria-label="返回上一页"
          className="flex items-center gap-1 text-sm text-blue-600 hover:underline"
        >
          <ArrowLeft size={16} />
          返回
        </button>
        <h1 className="text-xl font-bold">文档知识图谱</h1>
      </div>

      <DocumentEntitiesPanel data={data} isLoading={isLoading} />
    </div>
  )
}
