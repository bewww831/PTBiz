import { Building2 } from 'lucide-react'

function App() {
  return (
    <main className="min-h-screen bg-slate-100 flex items-center justify-center">
      <div className="rounded-2xl bg-white p-10 shadow-sm text-center">
        <div className="mx-auto mb-5 flex h-16 w-16 items-center justify-center rounded-xl bg-[#163653] text-white">
          <Building2 size={32} />
        </div>

        <h1 className="text-4xl font-bold text-[#163653]">
          PT<span className="text-[#45B8AC]">Biz</span>
        </h1>

        <p className="mt-3 text-slate-500">
          Business Management System
        </p>

        <div className="mt-6 rounded-lg bg-emerald-50 px-4 py-3 text-sm text-emerald-700">
          Frontend successfully initialised
        </div>

        <p className="mt-5 text-xs text-slate-400">
          Version 1.0.0 — Development
        </p>
      </div>
    </main>
  )
}

export default App