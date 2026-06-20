import { NavLink } from 'react-router-dom'
import {
  Upload,
  FileText,
  BookOpen,
  MessageSquare,
  LayoutDashboard,
  Layers,
} from 'lucide-react'

const links = [
  { to: '/dashboard', icon: LayoutDashboard, label: '仪表盘' },
  { to: '/upload', icon: Upload, label: '上传文档' },
  { to: '/batch-upload', icon: Layers, label: '批量导入' },
  { to: '/documents', icon: FileText, label: '文档列表' },
  { to: '/knowledge-bases', icon: BookOpen, label: '知识库' },
  { to: '/chat', icon: MessageSquare, label: '智能问答' },
]

export default function Sidebar() {
  return (
    <aside className="w-60 bg-gray-900 text-white flex flex-col min-h-screen">
      <div className="p-4 text-lg font-bold border-b border-gray-700">OfficeTool</div>
      <nav className="flex-1 p-2">
        {links.map(({ to, icon: Icon, label }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) =>
              `flex items-center gap-3 px-3 py-2 rounded mb-1 transition-colors ${
                isActive ? 'bg-blue-600 text-white' : 'text-gray-300 hover:bg-gray-800'
              }`
            }
          >
            <Icon size={18} />
            {label}
          </NavLink>
        ))}
      </nav>
    </aside>
  )
}
