export interface Document {
  id: string
  filename: string
  file_size: number
  file_type: string
  status: 'pending' | 'processing' | 'completed' | 'failed'
  progress: number
  error_msg: string | null
  created_at: string
  updated_at: string
}

export interface KnowledgeBase {
  id: string
  name: string
  description: string | null
  document_count: number
  created_at: string
  updated_at: string
}

export interface Reference {
  document_name: string
  chunk_id: string
  text: string
}

export interface ChatMessage {
  id: string
  role: 'user' | 'assistant' | 'system'
  content: string
  references_json: Reference[] | null
  feedback: string | null
  created_at: string
}

export interface Conversation {
  id: string
  title: string | null
  knowledge_base_id: string | null
  created_at: string
  updated_at: string
}
