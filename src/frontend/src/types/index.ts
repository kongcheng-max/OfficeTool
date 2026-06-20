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

// Phase 03: Tags
export interface Tag {
  id: string
  name: string
  color: string
  created_at: string
}

// Phase 03: Document Versions
export interface DocumentVersion {
  id: string
  version_num: number
  content_preview: string
  created_at: string
}

export interface VersionDetail extends DocumentVersion {
  content: string
  parse_result: Record<string, unknown> | null
}

// Phase 03: Dashboard
export interface DashboardStats {
  documents: {
    total: number
    pending: number
    processing: number
    completed: number
    failed: number
    success_rate: number
  }
  knowledge_bases: { total: number; total_documents: number }
  questions: {
    total: number
    today: number
    avg_per_day: number
    top_questions: Array<{ question: string; count: number }>
    feedback_useful: number
    feedback_not_useful: number
  }
  parsing: { avg_time_ms: number; queue_length: number }
}

// Phase 03: Batch
export interface BatchStatus {
  batch_id: string
  type: string
  status: string
  total: number
  completed: number
  failed: number
  error_msg: string | null
}

export interface BatchItemResult {
  id: string
  filename: string | null
  document_id: string | null
  status: string
  error_msg: string | null
}

export interface BatchCreateResponse {
  batch_id: string
  total: number
  status: string
}

// Phase 03: Feedback
export interface FeedbackReport {
  total_feedback: number
  useful: number
  not_useful: number
  useful_rate: number
  by_knowledge_base: Array<{
    kb_id: string
    kb_name: string
    useful: number
    not_useful: number
    rate: number
  }>
  recent_not_useful: Array<{
    message_id: string
    question: string
    answer_preview: string
    created_at: string
  }>
}

// Phase 03: Chat Rewrite
export interface RewriteRequest {
  question: string
  knowledge_base_id?: string | null
}

export interface RewriteResult {
  original: string
  rewritten: string
  alternatives: string[]
}

// Phase 03: Chat History Search
export interface ChatHistorySearchResult {
  message_id: string
  conversation_id: string
  question: string
  answer_preview: string
  created_at: string
}

export interface ChatHistorySearchParams {
  query?: string
  kb_id?: string
  page?: number
  page_size?: number
}

// Phase 03 Round 2: Knowledge Graph
export interface GraphEntity {
  name: string
  type: string
  doc_count?: number
}

export interface GraphRelation {
  subject: string
  relation: string
  object: string
}

export interface GraphSearchResult {
  document_id: string
  document_name: string
  matched_entities: GraphEntity[]
  entity_count: number
}

export interface DocumentEntities {
  document_id: string
  entities: GraphEntity[]
  relations: GraphRelation[]
}

export interface GraphSearchResponse {
  results: GraphSearchResult[]
}
