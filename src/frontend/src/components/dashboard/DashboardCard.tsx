interface DashboardCardProps {
  label: string
  value: string | number
  subtitle?: string
  icon: React.ReactNode
}

export default function DashboardCard({
  label,
  value,
  subtitle,
  icon,
}: DashboardCardProps) {
  return (
    <div className="bg-white rounded-lg shadow-sm border p-4 flex items-center gap-4">
      <div className="text-blue-500">{icon}</div>
      <div>
        <p className="text-sm text-gray-500">{label}</p>
        <p className="text-2xl font-bold">{value}</p>
        {subtitle && <p className="text-xs text-gray-400">{subtitle}</p>}
      </div>
    </div>
  )
}
