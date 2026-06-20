import { useState } from 'react'
import { Plus, Pencil, Trash2, X } from 'lucide-react'
import { HexColorPicker } from 'react-colorful'
import { useTags, useCreateTag, useUpdateTag, useDeleteTag } from '@/hooks/useTags'

interface TagManagerProps {
  onClose: () => void
}

export default function TagManager({ onClose }: TagManagerProps) {
  const { data: tags = [], isLoading } = useTags()
  const createTag = useCreateTag()
  const updateTag = useUpdateTag()
  const deleteTag = useDeleteTag()
  const [newName, setNewName] = useState('')
  const [newColor, setNewColor] = useState('#6B7280')
  const [editingId, setEditingId] = useState<string | null>(null)
  const [showPicker, setShowPicker] = useState(false)

  const handleCreate = () => {
    if (!newName.trim()) return
    createTag.mutate({ name: newName.trim(), color: newColor })
    setNewName('')
    setShowPicker(false)
  }

  return (
    <div className="fixed inset-0 bg-black/30 flex items-center justify-center z-50">
      <div className="bg-white rounded-lg shadow-xl w-full max-w-md p-6">
        <div className="flex justify-between items-center mb-4">
          <h3 className="text-lg font-semibold">标签管理</h3>
          <button onClick={onClose} className="p-1 hover:bg-gray-100 rounded">
            <X size={18} />
          </button>
        </div>
        <div className="flex gap-2 mb-4 items-start">
          <div className="relative">
            <button
              type="button"
              className="w-10 h-10 rounded border cursor-pointer"
              style={{ backgroundColor: newColor }}
              onClick={() => setShowPicker(!showPicker)}
              aria-label="选择颜色"
            />
            {showPicker && (
              <div className="absolute top-12 left-0 z-10">
                <div
                  className="fixed inset-0"
                  onClick={() => setShowPicker(false)}
                />
                <HexColorPicker
                  color={newColor}
                  onChange={setNewColor}
                />
              </div>
            )}
          </div>
          <input
            type="text"
            value={newName}
            onChange={e => setNewName(e.target.value)}
            placeholder="新标签名称"
            className="flex-1 border rounded px-2 py-1"
            onKeyDown={e => e.key === 'Enter' && handleCreate()}
          />
          <button
            onClick={handleCreate}
            className="bg-blue-600 text-white px-3 py-1 rounded hover:bg-blue-700"
          >
            <Plus size={16} />
          </button>
        </div>
        <div className="space-y-2 max-h-64 overflow-y-auto">
          {isLoading ? (
            <p className="text-gray-400">加载中...</p>
          ) : (
            tags.map(tag => (
              <div key={tag.id} className="flex items-center gap-2 py-1">
                <span
                  className="w-4 h-4 rounded-full flex-shrink-0"
                  style={{ backgroundColor: tag.color }}
                />
                {editingId === tag.id ? (
                  <input
                    type="text"
                    defaultValue={tag.name}
                    autoFocus
                    className="flex-1 border rounded px-2 py-0.5"
                    onBlur={e => {
                      updateTag.mutate({
                        id: tag.id,
                        name: e.target.value,
                      })
                      setEditingId(null)
                    }}
                    onKeyDown={e => {
                      if (e.key === 'Enter') {
                        updateTag.mutate({
                          id: tag.id,
                          name: e.currentTarget.value,
                        })
                        setEditingId(null)
                      }
                    }}
                  />
                ) : (
                  <span className="flex-1">{tag.name}</span>
                )}
                <button
                  onClick={() => setEditingId(tag.id)}
                  className="p-1 hover:bg-gray-100 rounded"
                >
                  <Pencil size={14} />
                </button>
                <button
                  onClick={() => deleteTag.mutate(tag.id)}
                  className="p-1 hover:bg-red-50 text-red-500 rounded"
                >
                  <Trash2 size={14} />
                </button>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  )
}
