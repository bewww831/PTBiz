import { NavLink } from "react-router-dom"
import { Building2 } from "lucide-react"
import { navigation } from "@/config/navigation"

interface SidebarProps {
  onNavigate?: () => void
}

export default function Sidebar({ onNavigate }: SidebarProps) {
  return (
    <aside className="flex h-full w-64 shrink-0 flex-col bg-[#163653] text-white">
      
      {/* Branding */}
      <div className="flex h-20 shrink-0 items-center gap-3 border-b border-white/10 px-5">
        <div className="rounded-xl bg-white/10 p-2.5">
          <Building2 size={24} />
        </div>

        <div>
          <div className="text-2xl font-bold tracking-tight">
            PT<span className="text-[#45B8AC]">Biz</span>
          </div>

          <p className="text-xs text-slate-300">
            Business Management
          </p>
        </div>
      </div>

      {/* Navigation */}
      <nav
        aria-label="Main navigation"
        className="flex-1 overflow-y-auto px-3 py-5"
      >
        {navigation.map((group) => (
          <div key={group.title} className="mb-6">
            <p className="mb-2 px-3 text-[11px] font-semibold uppercase tracking-wider text-slate-400">
              {group.title}
            </p>

            <div className="space-y-1">
              {group.items.map((item) => {
                const Icon = item.icon

                return (
                  <NavLink
                    key={item.path}
                    to={item.path}
                    end={item.path === "/"}
                    onClick={onNavigate}
                    className={({ isActive }) =>
                      `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-colors ${
                        isActive
                          ? "bg-[#45B8AC]/20 font-medium text-[#83E0D6]"
                          : "text-slate-300 hover:bg-white/10 hover:text-white"
                      }`
                    }
                  >
                    <Icon size={18} />
                    <span>{item.title}</span>
                  </NavLink>
                )
              })}
            </div>
          </div>
        ))}
      </nav>

      {/* Footer */}
      <div className="border-t border-white/10 px-5 py-4">
        <div className="flex items-center gap-2">
          <span className="h-2 w-2 rounded-full bg-[#45B8AC]" />
          <span className="text-xs text-slate-300">
            Development environment
          </span>
        </div>

        <p className="mt-2 text-xs text-slate-400">
          PTBiz v1.0.0
        </p>
      </div>

    </aside>
  )
}