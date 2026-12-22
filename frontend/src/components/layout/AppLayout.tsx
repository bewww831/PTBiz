import { useState } from "react"
import { Outlet } from "react-router-dom"

import {
  Sheet,
  SheetContent,
  SheetTitle,
  SheetDescription,
} from "@/components/ui/sheet"

import Sidebar from "./Sidebar"
import Header from "./Header"

export default function AppLayout() {
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)

  return (
    <div className="flex h-dvh overflow-hidden bg-slate-100">

      {/* Desktop sidebar */}
      <div className="hidden shrink-0 md:block">
        <Sidebar />
      </div>

      {/* Mobile sidebar */}
      <Sheet
        open={mobileMenuOpen}
        onOpenChange={setMobileMenuOpen}
      >
        <SheetContent
          side="left"
          className="w-64 gap-0 border-0 bg-[#163653] p-0 text-white"
        >
          <SheetTitle className="sr-only">
            PTBiz Navigation
          </SheetTitle>

          <SheetDescription className="sr-only">
            Navigate between PTBiz business modules.
          </SheetDescription>

          <Sidebar
            onNavigate={() => setMobileMenuOpen(false)}
          />
        </SheetContent>
      </Sheet>

      {/* Main application area */}
      <div className="flex min-w-0 flex-1 flex-col">

        <Header
          onMenuClick={() => setMobileMenuOpen(true)}
        />

        <main className="min-w-0 flex-1 overflow-y-auto p-4 md:p-6">
          <Outlet />
        </main>

      </div>

    </div>
  )
}