import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import ReferenceCard from './ReferenceCard'
import type { Reference } from '@/types'

interface Props {
  role: 'user' | 'assistant'
  content: string
  references?: Reference[] | null
}

export default function ChatBubble({ role, content, references }: Props) {
  const isUser = role === 'user'
  return (
    <div className={`flex ${isUser ? 'justify-end' : 'justify-start'} mb-4`}>
      <div className={`max-w-[80%] rounded-lg p-4 ${
        isUser ? 'bg-blue-600 text-white' : 'bg-white border text-gray-800'
      }`}>
        {isUser ? (
          <p className="whitespace-pre-wrap">{content}</p>
        ) : (
          <div className="prose prose-sm max-w-none">
            <ReactMarkdown remarkPlugins={[remarkGfm]}>{content}</ReactMarkdown>
          </div>
        )}
        {references && references.length > 0 && (
          <div className="mt-3 pt-3 border-t border-gray-200">
            <p className="text-xs text-gray-500 mb-2">引用来源：</p>
            {references.map((ref, i) => <ReferenceCard key={i} reference={ref} />)}
          </div>
        )}
      </div>
    </div>
  )
}
