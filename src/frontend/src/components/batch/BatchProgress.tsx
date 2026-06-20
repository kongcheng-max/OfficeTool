import { useBatchStatus } from '@/hooks/useBatch'
import { CheckCircle, Loader } from 'lucide-react'

interface BatchProgressProps {
  batchId: string
}

export default function BatchProgress({ batchId }: BatchProgressProps) {
  const { data, isLoading } = useBatchStatus(batchId)

  if (isLoading || !data) {
    return <div className="text-sm text-gray-400">加载进度...</div>
  }

  const pct =
    data.total > 0 ? Math.round((data.completed / data.total) * 100) : 0
  const isDone =
    data.status === 'completed' ||
    data.status === 'failed' ||
    data.status === 'cancelled'

  return (
    <div className="bg-white rounded-lg border p-4 space-y-2">
      <div className="flex items-center justify-between">
        <span className="text-sm font-medium">
          {isDone ? (
            <CheckCircle
              size={16}
              className="inline text-green-500 mr-1"
            />
          ) : (
            <Loader size={16} className="inline animate-spin mr-1" />
          )}
          {data.status === 'completed'
            ? '导入完成'
            : data.status === 'failed'
              ? '导入失败'
              : data.status === 'cancelled'
                ? '已取消'
                : '导入中...'}
        </span>
        <span className="text-sm text-gray-500">
          {data.completed}/{data.total}
        </span>
      </div>
      <div className="w-full bg-gray-200 rounded-full h-2">
        <div
          className="bg-blue-600 h-2 rounded-full transition-all"
          style={{ width: `${pct}%` }}
        />
      </div>
      {data.error_msg && (
        <p className="text-xs text-red-500">{data.error_msg}</p>
      )}
    </div>
  )
}
