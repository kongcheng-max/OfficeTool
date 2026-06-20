import { useState, useCallback } from 'react'
import type { Reference } from '@/types'

interface LocalMessage {
  id: string; role: 'user' | 'assistant'; content: string; references: Reference[] | null
}

export function useChat() {
  const [messages, setMessages] = useState<LocalMessage[]>([])
  const [isStreaming, setIsStreaming] = useState(false)

  const sendMessage = useCallback(async (question: string, kbId: string | null) => {
    const userMsg: LocalMessage = { id: crypto.randomUUID(), role: 'user', content: question, references: null }
    const assistantMsg: LocalMessage = { id: crypto.randomUUID(), role: 'assistant', content: '', references: null }
    setMessages(prev => [...prev, userMsg, assistantMsg])
    setIsStreaming(true)

    try {
      const resp = await fetch('/api/v1/chat/completions', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ question, knowledge_base_id: kbId, top_k: 5 }),
      })

      const reader = resp.body?.getReader()
      if (!reader) return
      const decoder = new TextDecoder()
      let buffer = ''

      while (true) {
        const { done, value } = await reader.read()
        if (done) break
        buffer += decoder.decode(value, { stream: true })
        const lines = buffer.split('\n')
        buffer = lines.pop() || ''

        for (const line of lines) {
          if (line.startsWith('data: ')) {
            const data = line.slice(6)
            if (line.startsWith('data: {"text"')) {
              try { assistantMsg.content += JSON.parse(data).text } catch {}
            } else if (line.startsWith('data: [')) {
              try { assistantMsg.references = JSON.parse(data) } catch {}
            }
          }
        }
        setMessages(prev => prev.map(m => m.id === assistantMsg.id ? { ...assistantMsg } : m))
      }
    } catch (e) {
      assistantMsg.content = '请求失败，请重试'
    } finally {
      setIsStreaming(false)
      setMessages(prev => prev.map(m => m.id === assistantMsg.id ? { ...assistantMsg } : m))
    }
  }, [])

  return { messages, sendMessage, isStreaming }
}
