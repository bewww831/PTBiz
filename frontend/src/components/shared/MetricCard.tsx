import type { LucideIcon } from "lucide-react"

import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"

interface MetricCardProps {
  title: string
  value: string
  description: string
  icon: LucideIcon
}

export default function MetricCard({
  title,
  value,
  description,
  icon: Icon,
}: MetricCardProps) {
  return (
    <Card className="gap-3 border-slate-200 bg-white shadow-sm">

      <CardHeader className="flex flex-row items-center justify-between pb-0">
        <CardTitle className="text-sm font-medium text-slate-500">
          {title}
        </CardTitle>

        <div className="rounded-lg bg-[#45B8AC]/10 p-2">
          <Icon size={19} className="text-[#238F85]" />
        </div>
      </CardHeader>

      <CardContent>
        <p className="text-2xl font-bold tracking-tight text-[#163653]">
          {value}
        </p>

        <p className="mt-2 text-xs text-slate-500">
          {description}
        </p>
      </CardContent>

    </Card>
  )
}