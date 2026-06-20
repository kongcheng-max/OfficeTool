import { useDashboardStats } from '@/hooks/useDashboard'
import { useFeedbackReport } from '@/hooks/useFeedback'
import DashboardCard from '@/components/dashboard/DashboardCard'
import TopQuestions from '@/components/dashboard/TopQuestions'
import FeedbackChart from '@/components/dashboard/FeedbackChart'
import { FileText, Database, MessageSquare, Clock } from 'lucide-react'

export default function DashboardPage() {
  const { data: stats, isLoading } = useDashboardStats()
  const { data: feedback } = useFeedbackReport()

  if (isLoading)
    return <div className="p-8 text-gray-400">加载仪表盘...</div>
  if (!stats)
    return <div className="p-8 text-gray-400">暂无数据</div>

  return (
    <div className="p-6 space-y-6">
      <h1 className="text-2xl font-bold">仪表盘</h1>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        <DashboardCard
          label="文档总数"
          value={stats.documents.total}
          subtitle={`完成率 ${(stats.documents.success_rate * 100).toFixed(0)}%`}
          icon={<FileText size={24} />}
        />
        <DashboardCard
          label="知识库"
          value={stats.knowledge_bases.total}
          subtitle={`${stats.knowledge_bases.total_documents} 篇文档`}
          icon={<Database size={24} />}
        />
        <DashboardCard
          label="今日问答"
          value={stats.questions.today}
          subtitle={`日均 ${stats.questions.avg_per_day}`}
          icon={<MessageSquare size={24} />}
        />
        <DashboardCard
          label="待处理"
          value={stats.parsing.queue_length}
          subtitle={`已处理 ${stats.parsing.queue_length} 项`}
          icon={<Clock size={24} />}
        />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <TopQuestions questions={stats.questions.top_questions} />
        <FeedbackChart
          useful={feedback?.useful ?? 0}
          notUseful={feedback?.not_useful ?? 0}
        />
      </div>
    </div>
  )
}
