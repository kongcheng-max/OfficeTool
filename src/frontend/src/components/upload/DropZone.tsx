import { useCallback, useState } from 'react'
import { useDropzone } from 'react-dropzone'
import { Upload, File } from 'lucide-react'
import { useUploadDocument } from '@/hooks/useDocuments'

export default function DropZone() {
  const upload = useUploadDocument()
  const [files, setFiles] = useState<{ file: File; status: string }[]>([])

  const onDrop = useCallback((accepted: File[]) => {
    const newFiles = accepted.map(f => ({ file: f, status: 'pending' }))
    setFiles(prev => [...prev, ...newFiles])
    accepted.forEach(async (file, i) => {
      try {
        await upload.mutateAsync(file)
        setFiles(prev => prev.map((f, j) => j === i + prev.length - accepted.length ? { ...f, status: 'done' } : f))
      } catch {
        setFiles(prev => prev.map((f, j) => j === i + prev.length - accepted.length ? { ...f, status: 'error' } : f))
      }
    })
  }, [upload])

  const { getRootProps, getInputProps, isDragActive } = useDropzone({
    onDrop, maxSize: 100 * 1024 * 1024,
  })

  return (
    <div>
      <div
        {...getRootProps()}
        className={`border-2 border-dashed rounded-lg p-12 text-center cursor-pointer transition-colors ${
          isDragActive ? 'border-blue-500 bg-blue-50' : 'border-gray-300 hover:border-gray-400'
        }`}
      >
        <input {...getInputProps()} />
        <Upload className="mx-auto mb-4 text-gray-400" size={48} />
        <p className="text-gray-600">拖拽文件到此处，或点击选择文件</p>
        <p className="text-sm text-gray-400 mt-2">支持 PDF、DOCX、XLSX 等格式，最大 100MB</p>
      </div>
      {files.length > 0 && (
        <ul className="mt-4 space-y-2">
          {files.map((f, i) => (
            <li key={i} className="flex items-center gap-2 p-2 bg-white rounded border">
              <File size={16} />
              <span className="flex-1 text-sm">{f.file.name}</span>
              <span className={`text-xs px-2 py-0.5 rounded ${
                f.status === 'done' ? 'bg-green-100 text-green-700' :
                f.status === 'error' ? 'bg-red-100 text-red-700' : 'bg-yellow-100 text-yellow-700'
              }`}>
                {f.status === 'done' ? '完成' : f.status === 'error' ? '失败' : '上传中'}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
