import { Menu, UserCircle, ChevronRight } from "lucide-react"
import { useLocation } from "react-router-dom"
import { navigation } from "@/config/navigation"

interface HeaderProps {
  onMenuClick: () => void
}

export default function Header({ onMenuClick }: HeaderProps) {
  const location = useLocation()

  const currentGroup = navigation.find((group) =>
    group.items.some((item) => item.path === location.pathname)
  )

  const currentPage = currentGroup?.items.find(
    (item) => item.path === location.pathname
  )

  return (
    <header className="flex h-16 shrink-0 items-center justify-between border-b border-slate-200 bg-white px-4 md:px-6">

      {/* Breadcrumb */}
      <div className="flex items-center gap-3">
        <button
          type="button"
          onClick={onMenuClick}
          className="rounded-lg p-2 text-slate-600 hover:bg-slate-100 md:hidden"
          aria-label="Open navigation"
        >
          <Menu size={22} />
        </button>

        <div className="flex items-center gap-2 text-sm">
          <span className="hidden text-slate-400 sm:inline">
            {currentGroup?.title ?? "Workspace"}
          </span>

          <ChevronRight
            size={14}
            className="hidden text-slate-400 sm:block"
          />

          <span className="font-medium text-slate-700">
            {currentPage?.title ?? "PTBiz"}
          </span>
        </div>
      </div>

      {/* Temporary user profile */}
      <div className="flex items-center gap-3">
        <UserCircle size={32} className="text-slate-500" />

        <div className="hidden sm:block">
          <p className="text-sm font-medium text-slate-700">
            Development User
          </p>

          <p className="text-xs text-slate-400">
            Local environment
          </p>
        </div>
      </div>

    </header>
  )
}