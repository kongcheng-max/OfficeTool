import { useTags, useDocumentTags, useUpdateDocumentTags } from '@/hooks/useTags'

interface TagSelectorProps {
  documentId: string
}

export default function TagSelector({ documentId }: TagSelectorProps) {
  const { data: allTags = [] } = useTags()
  const { data: docTags = [] } = useDocumentTags(documentId)
  const updateTags = useUpdateDocumentTags(documentId)
  const selectedIds = docTags.map(t => t.id)

  const toggle = (tagId: string) => {
    const newIds = selectedIds.includes(tagId)
      ? selectedIds.filter(id => id !== tagId)
      : [...selectedIds, tagId]
    updateTags.mutate(newIds)
  }

  return (
    <div className="flex flex-wrap gap-1">
      {allTags.map(tag => (
        <button
          key={tag.id}
          onClick={() => toggle(tag.id)}
          className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-xs transition-colors ${
            selectedIds.includes(tag.id)
              ? 'text-white'
              : 'bg-gray-100 text-gray-600 hover:bg-gray-200'
          }`}
          style={
            selectedIds.includes(tag.id)
              ? { backgroundColor: tag.color }
              : undefined
          }
        >
          {tag.name}
        </button>
      ))}
    </div>
  )
}
