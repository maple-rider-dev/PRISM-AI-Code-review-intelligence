import { Triangle } from 'lucide-react'
import { Link, Outlet } from 'react-router'

export function AppShell() {
  return (
    <div className="flex min-h-dvh flex-col">
      <header className="border-b border-line">
        <div className="mx-auto flex h-14 max-w-5xl items-center px-6">
          <Link to="/" className="flex items-center gap-2 text-sm font-semibold">
            <Triangle className="size-4 text-accent" aria-hidden />
            PRISM
          </Link>
        </div>
      </header>
      <main className="mx-auto w-full max-w-5xl flex-1 px-6 py-12">
        <Outlet />
      </main>
    </div>
  )
}
