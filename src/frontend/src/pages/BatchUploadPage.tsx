import { useState, useCallback } from 'react'
import { useDropzone } from 'react-dropzone'
import { Upload, X } from 'lucide-react'
import { useBatchImport, useBatchStatus, useBatchResults } from '@/hooks/useBatch'

export default function BatchUploadPage() {
  const [files, setFiles] = useState<File[]>([])
  const [batchId, setBatchId] = useState<string | null>(null)
  const importBatch = useBatchImport()
  const { data: status } = useBatchStatus(batchId)
  const { data: results } = useBatchResults(batchId)

  const onDrop = useCallback((accepted: File[]) => {
    setFiles(prev => [...prev, ...accepted])
  }, [])

  const { getRootProps, getInputProps, isDragActive } = useDropzone({ onDrop })

  const handleUpload = () => {
    if (files.length === 0) return
    importBatch.mutate(
      { files },
      { onSuccess: (data) => setBatchId(data.batch_id) },
    )
  }

  return (
    <div className="p-6 space-y-6">
      <h1 className="text-2xl font-bold">批量导入</h1>

      <div
        {...getRootProps()}
        className={`border-2 border-dashed rounded-lg p-12 text-center cursor-pointer transition-colors ${
          isDragActive
            ? 'border-blue-500 bg-blue-50'
            : 'border-gray-300 hover:border-gray-400'
        }`}
      >
        <input {...getInputProps()} />
        <Upload size={40} className="mx-auto text-gray-400 mb-3" />
        <p className="text-gray-500">
          拖拽文件到此处，或点击选择（最多 50 个）
        </p>
      </div>

      {files.length > 0 && (
        <div>
          <h3 className="font-medium mb-2">已选文件 ({files.length})</h3>
          <div className="space-y-1 max-h-64 overflow-y-auto">
            {files.map((f, i) => (
              <div
                key={`${f.name}-${i}`}
                className="flex items-center justify-between text-sm py-1 border-b"
              >
                <span>{f.name}</span>
                <button
                  onClick={() =>
                    setFiles(prev => prev.filter((_, j) => j !== i))
                  }
                  className="text-red-500"
                >
                  <X size={14} />
                </button>
              </div>
            ))}
          </div>
          <button
            onClick={handleUpload}
            disabled={importBatch.isPending}
            className="mt-4 bg-blue-600 text-white px-6 py-2 rounded hover:bg-blue-700 disabled:opacity-50"
          >
            {importBatch.isPending ? '上传中...' : '开始批量导入'}
          </button>
        </div>
      )}

      {batchId && status && (
        <div className="bg-white rounded-lg border p-4 space-y-2">
          <div className="flex justify-between text-sm">
            <span>
              {status.status === 'completed'
                ? '✅ 完成'
                : status.status === 'failed'
                  ? '❌ 失败'
                  : '⏳ 处理中'}
            </span>
            <span>
              {status.completed}/{status.total}
            </span>
          </div>
          <div className="w-full bg-gray-200 rounded-full h-2">
            <div
              className="bg-blue-600 h-2 rounded-full transition-all"
              style={{
                width: `${status.total > 0 ? Math.round((status.completed / status.total) * 100) : 0}%`,
              }}
            />
          </div>
        </div>
      )}

      {batchId && results && results.items.length > 0 && (
        <div className="bg-white rounded-lg border p-4">
          <h3 className="font-medium mb-2">导入结果</h3>
          <div className="space-y-1 max-h-64 overflow-y-auto">
            {results.items.map((item) => (
              <div
                key={item.id}
                className="flex items-center justify-between text-sm py-1 border-b"
              >
                <span>{item.filename ?? item.id}</span>
                <span
                  className={
                    item.status === 'completed'
                      ? 'text-green-600'
                      : item.status === 'failed'
                        ? 'text-red-500'
                        : 'text-gray-500'
                  }
                >
                  {item.status === 'completed'
                    ? '成功'
                    : item.status === 'failed'
                      ? item.error_msg ?? '失败'
                      : item.status}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
