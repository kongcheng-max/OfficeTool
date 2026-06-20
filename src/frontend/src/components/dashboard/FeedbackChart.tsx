import {
  PieChart,
  Pie,
  Cell,
  ResponsiveContainer,
  Legend,
} from 'recharts'
import type { PieLabelRenderProps } from 'recharts'

interface FeedbackChartProps {
  useful: number
  notUseful: number
}

const COLORS = ['#10B981', '#EF4444']

export default function FeedbackChart({
  useful,
  notUseful,
}: FeedbackChartProps) {
  const data = [
    { name: '有用', value: useful },
    { name: '无用', value: notUseful },
  ]
  const total = useful + notUseful

  const renderLabel = (props: PieLabelRenderProps) => {
    const { name, value } = props
    return `${name ?? ''}: ${value ?? 0}`
  }

  return (
    <div className="bg-white rounded-lg shadow-sm border p-4">
      <h4 className="font-medium text-gray-600 mb-3">反馈统计</h4>
      {total === 0 ? (
        <p className="text-gray-400 text-sm">暂无反馈数据</p>
      ) : (
        <ResponsiveContainer width="100%" height={200}>
          <PieChart>
            <Pie
              data={data}
              cx="50%"
              cy="50%"
              innerRadius={40}
              outerRadius={70}
              dataKey="value"
              label={renderLabel}
            >
              {data.map((_, i) => (
                <Cell key={i} fill={COLORS[i]} />
              ))}
            </Pie>
            <Legend />
          </PieChart>
        </ResponsiveContainer>
      )}
    </div>
  )
}
