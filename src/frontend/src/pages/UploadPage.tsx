import DropZone from '@/components/upload/DropZone'

export default function UploadPage() {
  return (
    <div>
      <h1 className="text-2xl font-bold mb-6">上传文档</h1>
      <DropZone />
    </div>
  )
}
