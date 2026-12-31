import { Triangle } from 'lucide-react'
import { Link, NavLink, Outlet } from 'react-router'

const LINKS = [
  { to: '/', label: 'Repositories' },
  { to: '/analyses', label: 'History' },
  { to: '/status', label: 'Status' },
]

export function AppShell() {
  return (
    <div className="flex min-h-dvh flex-col">
      <a
        href="#content"
        className="sr-only focus:not-sr-only focus:absolute focus:bg-canvas focus:p-3"
      >
        Skip to content
      </a>
      <header className="border-b border-line">
        <div className="mx-auto flex h-14 max-w-screen-2xl items-center gap-4 px-4 sm:gap-8 sm:px-6">
          <Link to="/" className="flex items-center gap-2 text-sm font-semibold">
            <Triangle className="size-4 text-accent" aria-hidden />
            PRISM
          </Link>
          <nav aria-label="Main" className="flex gap-4 text-sm">
            {LINKS.map(({ to, label }) => (
              <NavLink
                key={to}
                to={to}
                end={to === '/'}
                className={({ isActive }) => (isActive ? 'text-ink' : 'text-muted hover:text-ink')}
              >
                {label}
              </NavLink>
            ))}
          </nav>
        </div>
      </header>
      <main
        id="content"
        tabIndex={-1}
        className="mx-auto w-full max-w-screen-2xl flex-1 px-4 py-8 outline-none sm:px-6"
      >
        <Outlet />
      </main>
    </div>
  )
}
