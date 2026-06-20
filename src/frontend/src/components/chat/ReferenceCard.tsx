import type { Reference } from '@/types'
import { FileText } from 'lucide-react'

export default function ReferenceCard({ reference }: { reference: Reference }) {
  return (
    <div className="flex items-start gap-2 p-2 bg-gray-50 rounded text-xs text-gray-600 mb-1">
      <FileText size={12} className="mt-0.5 shrink-0" />
      <div>
        <p className="font-medium">{reference.document_name}</p>
        <p className="text-gray-400 line-clamp-2">{reference.text}</p>
      </div>
    </div>
  )
}
