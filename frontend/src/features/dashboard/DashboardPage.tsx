import {
  Banknote,
  Wallet,
  RotateCcw,
  Percent,
  ChartNoAxesCombined,
  FileText,
} from "lucide-react"

import {
  Card,
  CardContent,
  CardHeader,
  CardTitle,
} from "@/components/ui/card"

import PageHeader from "@/components/shared/PageHeader"
import MetricCard from "@/components/shared/MetricCard"
import SystemStatus from "./SystemStatus";

const metrics = [
  {
    title: "Total Sales",
    value: "—",
    description: "Net sales for the selected period",
    icon: Banknote,
  },
  {
    title: "Outstanding",
    value: "—",
    description: "Unpaid customer balances",
    icon: Wallet,
  },
  {
    title: "Total Returns",
    value: "—",
    description: "Returns and credit adjustments",
    icon: RotateCcw,
  },
  {
    title: "Commission",
    value: "—",
    description: "Salesman commission summary",
    icon: Percent,
  },
]

export default function DashboardPage() {
  return (
    <div>

      <PageHeader
        title="Dashboard"
        description="Overview of your business operations."
      />

      {/* Summary metrics */}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {metrics.map((metric) => (
          <MetricCard key={metric.title} {...metric} />
        ))}
      </div>

      {/* Dashboard panels */}
      <div className="mt-6 grid gap-4 xl:grid-cols-2">

        {/* Sales overview */}
        <Card className="border-slate-200 shadow-sm">
          <CardHeader>
            <CardTitle className="text-base">
              Sales Overview
            </CardTitle>
          </CardHeader>

          <CardContent className="flex h-64 flex-col items-center justify-center gap-3">
            <ChartNoAxesCombined
              size={36}
              className="text-slate-300"
            />

            <p className="text-sm font-medium text-slate-600">
              Sales data unavailable
            </p>

            <p className="max-w-xs text-center text-xs text-slate-400">
              Sales information will appear after the
              backend and database are connected.
            </p>
          </CardContent>
        </Card>

        {/* Recent invoices */}
        <Card className="border-slate-200 shadow-sm">
          <CardHeader>
            <CardTitle className="text-base">
              Recent Invoices
            </CardTitle>
          </CardHeader>

          <CardContent className="flex h-64 flex-col items-center justify-center gap-3">
            <FileText size={36} className="text-slate-300" />

            <p className="text-sm font-medium text-slate-600">
              Invoice data unavailable
            </p>

            <p className="max-w-xs text-center text-xs text-slate-400">
              Recent invoices will appear once the
              invoicing module is connected.
            </p>
          </CardContent>
        </Card>

      </div>
      <SystemStatus />
    </div>
  )
}