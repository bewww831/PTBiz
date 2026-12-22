
import { Link } from "react-router-dom"
import { ArrowLeft } from "lucide-react"

import { buttonVariants } from "@/components/ui/button"

export default function NotFoundPage() {
  return (
    <div className="flex min-h-[60vh] flex-col items-center justify-center gap-4">

      <h1 className="text-6xl font-bold text-[#163653]">
        404
      </h1>

      <h2 className="text-xl font-semibold text-slate-700">
        Page not found
      </h2>

      <p className="text-center text-sm text-slate-500">
        The requested page does not exist.
      </p>

      <Link
        to="/"
        className={buttonVariants({
          className: "gap-2 bg-[#163653] text-white hover:bg-[#244b6b]",
        })}
      >
        <ArrowLeft size={16} />
        Back to Dashboard
      </Link>

    </div>
  )
}
