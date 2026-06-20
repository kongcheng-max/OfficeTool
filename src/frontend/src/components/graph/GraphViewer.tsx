import ReactECharts from 'echarts-for-react'
import type { GraphEntity, GraphRelation } from '@/types'

const ENTITY_COLORS: Record<string, string> = {
  person: '#3B82F6',
  organization: '#10B981',
  date: '#F59E0B',
  amount: '#EF4444',
  document_id: '#8B5CF6',
}
const DEFAULT_COLOR = '#6B7280'

interface Props {
  entities: GraphEntity[]
  relations: GraphRelation[]
  onNodeClick?: (name: string, type: string) => void
}

export default function GraphViewer({ entities, relations, onNodeClick }: Props) {
  if (!entities.length) {
    return <div className="text-gray-400 text-center py-12">暂无图谱数据</div>
  }

  const nodes = entities.map((e) => ({
    id: e.name,
    name: e.name,
    category: e.type,
    symbolSize: e.doc_count ? Math.min(20 + e.doc_count * 5, 50) : 25,
    itemStyle: { color: ENTITY_COLORS[e.type] || DEFAULT_COLOR },
  }))

  const uniqueNodes = nodes.filter((n, i, arr) => arr.findIndex(x => x.id === n.id) === i)

  const links = relations.map(r => ({
    source: r.subject,
    target: r.object,
    label: { show: true, formatter: r.relation, fontSize: 10 },
  }))

  const option = {
    tooltip: {
      formatter: (params: { data?: { name?: string; category?: string } }) => {
        if (params.data?.name) {
          return `${params.data.name}<br/>类型: ${params.data.category || '-'}`
        }
        return ''
      },
    },
    legend: {
      data: Object.keys(ENTITY_COLORS),
      bottom: 0,
    },
    series: [
      {
        type: 'graph',
        layout: 'force',
        data: uniqueNodes,
        links,
        roam: true,
        draggable: true,
        force: { repulsion: 200, edgeLength: [100, 300] },
        label: { show: true, fontSize: 11 },
        categories: Object.keys(ENTITY_COLORS).map(k => ({ name: k })),
        emphasis: { focus: 'adjacency' },
      },
    ],
  }

  const onEvents = onNodeClick
    ? {
        click: (params: { data?: { name?: string; category?: string } }) => {
          if (params.data?.name && params.data?.category) {
            onNodeClick(params.data.name, params.data.category)
          }
        },
      }
    : undefined

  return (
    <div className="w-full h-[500px] border rounded-lg bg-white">
      <ReactECharts option={option} style={{ height: '100%', width: '100%' }} onEvents={onEvents} />
    </div>
  )
}
