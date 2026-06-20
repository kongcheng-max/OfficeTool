import { Routes, Route, Navigate } from 'react-router-dom'
import MainLayout from '@/components/layout/MainLayout'
import UploadPage from '@/pages/UploadPage'
import DocumentListPage from '@/pages/DocumentListPage'
import KnowledgeBasePage from '@/pages/KnowledgeBasePage'
import ChatPage from '@/pages/ChatPage'
import DashboardPage from '@/pages/DashboardPage'
import BatchUploadPage from '@/pages/BatchUploadPage'
import DocumentGraphPage from '@/pages/DocumentGraphPage'

export default function App() {
  return (
    <Routes>
      <Route element={<MainLayout />}>
        <Route path="/" element={<Navigate to="/dashboard" replace />} />
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/upload" element={<UploadPage />} />
        <Route path="/batch-upload" element={<BatchUploadPage />} />
        <Route path="/documents" element={<DocumentListPage />} />
        <Route path="/knowledge-bases" element={<KnowledgeBasePage />} />
        <Route path="/chat" element={<ChatPage />} />
        <Route path="/chat/:conversationId" element={<ChatPage />} />
        <Route path="/documents/:id/graph" element={<DocumentGraphPage />} />
      </Route>
    </Routes>
  )
}
