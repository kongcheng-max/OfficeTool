import { useState } from 'react'
import { useKnowledgeBases } from '@/hooks/useKnowledgeBases'
import { useChat } from '@/hooks/useChat'
import ChatBubble from '@/components/chat/ChatBubble'
import ChatInput from '@/components/chat/ChatInput'

export default function ChatPage() {
  const { data: kbs } = useKnowledgeBases()
  const [selectedKbId, setSelectedKbId] = useState<string | null>(null)
  const { messages, sendMessage, isStreaming, rewrittenText } = useChat()

  return (
    <div className="flex flex-col h-[calc(100vh-6rem)]">
      <div className="flex items-center justify-between mb-4">
        <h1 className="text-2xl font-bold">智能问答</h1>
        <select value={selectedKbId || ''}
          onChange={e => setSelectedKbId(e.target.value || null)}
          className="px-3 py-2 border rounded">
          <option value="">所有知识库</option>
          {kbs?.map(kb => <option key={kb.id} value={kb.id}>{kb.name}</option>)}
        </select>
      </div>
      <div className="flex-1 overflow-y-auto mb-4">
        {messages.length === 0 && (
          <div className="text-center text-gray-400 mt-20">
            <p className="text-lg">开始提问</p>
            <p className="text-sm">选择知识库范围，输入问题获取基于文档的答案</p>
          </div>
        )}
        {messages.map((msg, idx) => (
          <div key={msg.id}>
            {rewrittenText &&
              msg.role === 'assistant' &&
              idx === messages.length - 1 && (
                <div className="text-xs text-gray-400 italic mb-2 ml-4">
                  已改写查询：{rewrittenText}
                </div>
              )}
            <ChatBubble
              role={msg.role}
              content={msg.content}
              references={msg.references}
            />
          </div>
        ))}
        {isStreaming && <div className="text-sm text-gray-400">AI 正在思考...</div>}
      </div>
      <ChatInput onSend={(text) => sendMessage(text, selectedKbId)} disabled={isStreaming} />
    </div>
  )
}
