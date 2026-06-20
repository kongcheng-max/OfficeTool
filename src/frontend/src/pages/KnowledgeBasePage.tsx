import { useState } from 'react'
import { useKnowledgeBases, useCreateKnowledgeBase, useDeleteKnowledgeBase } from '@/hooks/useKnowledgeBases'
import { BookOpen, Plus, Trash2 } from 'lucide-react'

export default function KnowledgeBasePage() {
  const { data: kbs, isLoading } = useKnowledgeBases()
  const create = useCreateKnowledgeBase()
  const del = useDeleteKnowledgeBase()
  const [name, setName] = useState('')
  const [desc, setDesc] = useState('')
  const [showForm, setShowForm] = useState(false)

  const handleCreate = async () => {
    if (!name.trim()) return
    await create.mutateAsync({ name, description: desc })
    setName(''); setDesc(''); setShowForm(false)
  }

  if (isLoading) return <div className="text-gray-500">加载中...</div>

  return (
    <div>
      <div className="flex items-center justify-between mb-6">
        <h1 className="text-2xl font-bold">知识库管理</h1>
        <button onClick={() => setShowForm(!showForm)}
          className="flex items-center gap-2 px-4 py-2 bg-blue-600 text-white rounded-lg hover:bg-blue-700">
          <Plus size={18} /> 创建知识库
        </button>
      </div>
      {showForm && (
        <div className="mb-6 p-4 bg-white rounded-lg border space-y-3">
          <input value={name} onChange={e => setName(e.target.value)} placeholder="知识库名称"
            className="w-full px-3 py-2 border rounded" />
          <input value={desc} onChange={e => setDesc(e.target.value)} placeholder="描述（可选）"
            className="w-full px-3 py-2 border rounded" />
          <button onClick={handleCreate} disabled={!name.trim()}
            className="px-4 py-2 bg-green-600 text-white rounded hover:bg-green-700 disabled:opacity-50">确认创建</button>
        </div>
      )}
      <div className="grid gap-3">
        {kbs?.map(kb => (
          <div key={kb.id} className="flex items-center gap-4 p-4 bg-white rounded-lg border">
            <BookOpen className="text-purple-500" size={24} />
            <div className="flex-1">
              <p className="font-medium">{kb.name}</p>
              <p className="text-sm text-gray-500">{kb.description || '无描述'} · {kb.document_count} 篇文档</p>
            </div>
            <button onClick={() => del.mutate(kb.id)} className="text-gray-400 hover:text-red-500">
              <Trash2 size={18} />
            </button>
          </div>
        ))}
        {kbs?.length === 0 && <p className="text-gray-400 text-center py-8">暂无知识库</p>}
      </div>
    </div>
  )
}
