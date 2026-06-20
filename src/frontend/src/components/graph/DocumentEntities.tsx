import GraphViewer from './GraphViewer'
import type { DocumentEntities } from '@/types'

interface Props {
  data: DocumentEntities | undefined
  isLoading: boolean
}

export default function DocumentEntitiesPanel({ data, isLoading }: Props) {
  if (isLoading) {
    return <div className="text-gray-400 text-center py-8">加载图谱数据...</div>
  }

  if (!data || (!data.entities.length && !data.relations.length)) {
    return <div className="text-gray-400 text-center py-8">该文档暂无图谱数据</div>
  }

  return (
    <div className="space-y-6">
      <GraphViewer entities={data.entities} relations={data.relations} />

      {/* Entity list */}
      <div>
        <h3 className="text-sm font-semibold mb-2">实体列表</h3>
        <div className="flex flex-wrap gap-2">
          {data.entities.map((e, i) => (
            <span
              key={`${e.name}-${i}`}
              className="inline-flex items-center gap-1 px-2 py-1 rounded text-xs text-white"
              style={{
                backgroundColor:
                  e.type === 'person' ? '#3B82F6' :
                  e.type === 'organization' ? '#10B981' :
                  e.type === 'date' ? '#F59E0B' :
                  e.type === 'amount' ? '#EF4444' :
                  e.type === 'document_id' ? '#8B5CF6' : '#6B7280',
              }}
            >
              {e.name}
              <span className="opacity-60">({e.type})</span>
            </span>
          ))}
        </div>
      </div>

      {/* Relations table */}
      {data.relations.length > 0 && (
        <div>
          <h3 className="text-sm font-semibold mb-2">关系列表</h3>
          <table className="w-full text-sm border">
            <thead className="bg-gray-50">
              <tr>
                <th className="text-left p-2 border">主体</th>
                <th className="text-left p-2 border">关系</th>
                <th className="text-left p-2 border">客体</th>
              </tr>
            </thead>
            <tbody>
              {data.relations.map((r, i) => (
                <tr key={i}>
                  <td className="p-2 border">{r.subject}</td>
                  <td className="p-2 border text-blue-600">{r.relation}</td>
                  <td className="p-2 border">{r.object}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
