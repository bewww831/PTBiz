import { Construction } from "lucide-react"

import {
  Card,
  CardContent,
} from "@/components/ui/card"

import PageHeader from "./PageHeader"

interface PlaceholderPageProps {
  title: string
}

export default function PlaceholderPage({
  title,
}: PlaceholderPageProps) {
  return (
    <div>

      <PageHeader
        title={title}
        description={`Manage ${title.toLowerCase()} in PTBiz.`}
      />

      <Card className="border-slate-200 shadow-sm">
        <CardContent className="flex min-h-80 flex-col items-center justify-center gap-4 p-8">

          <div className="rounded-full bg-slate-100 p-5">
            <Construction
              size={36}
              className="text-slate-400"
            />
          </div>

          <h2 className="text-lg font-semibold text-slate-700">
            Module under development
          </h2>

          <p className="max-w-md text-center text-sm text-slate-500">
            This module will be implemented after the
            backend and database foundation is complete.
          </p>

        </CardContent>
      </Card>

    </div>
  )
}