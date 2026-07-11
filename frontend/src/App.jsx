import { useEffect, useState } from 'react'
import { NavLink, Outlet } from 'react-router-dom'

function useTheme() {
  const [theme, setTheme] = useState(() =>
    document.documentElement.classList.contains('dark') ? 'dark' : 'light'
  )

  useEffect(() => {
    const root = document.documentElement
    root.classList.toggle('dark', theme === 'dark')
    try {
      localStorage.setItem('theme', theme)
    } catch {}
  }, [theme])

  return [theme, () => setTheme((t) => (t === 'dark' ? 'light' : 'dark'))]
}

function Logo(props) {
  return (
    <svg viewBox="0 0 32 32" {...props}>
      <defs>
        <linearGradient id="ffLogo" x1="0" y1="0" x2="32" y2="32" gradientUnits="userSpaceOnUse">
          <stop stopColor="#6366F1" />
          <stop offset="1" stopColor="#8B5CF6" />
        </linearGradient>
      </defs>
      <rect width="32" height="32" rx="9" fill="url(#ffLogo)" />
      <g fill="none" stroke="#ffffff" strokeLinecap="round" strokeLinejoin="round">
        <circle cx="13.5" cy="13.5" r="6.8" strokeWidth="2.6" />
        <line x1="18.6" y1="18.6" x2="24.5" y2="24.5" strokeWidth="2.6" />
        <line x1="11" y1="16.1" x2="16.4" y2="10.7" strokeWidth="1.9" />
        <polyline points="13.5,10.7 16.4,10.7 16.4,13.6" strokeWidth="1.9" />
      </g>
    </svg>
  )
}

function SunIcon(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
      strokeLinecap="round" strokeLinejoin="round" {...props}>
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" />
    </svg>
  )
}

function MoonIcon(props) {
  return (
    <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2"
      strokeLinecap="round" strokeLinejoin="round" {...props}>
      <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z" />
    </svg>
  )
}

const linkClass = ({ isActive }) =>
  `px-3.5 py-1.5 rounded-full text-sm font-medium transition-all duration-200 ${
    isActive
      ? 'bg-indigo-600 text-white shadow-sm'
      : 'text-slate-500 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100'
  }`

export default function App() {
  const [theme, toggleTheme] = useTheme()

  return (
    <div className="min-h-screen">
      <nav className="sticky top-0 z-20 border-b border-slate-200/70 bg-white/70 backdrop-blur-xl transition-colors duration-300 dark:border-slate-800/70 dark:bg-slate-950/70">
        <div className="mx-auto flex max-w-app items-center justify-between px-4 py-3">
          <span className="flex items-center gap-2 text-lg font-bold tracking-tight">
            <Logo className="h-8 w-8 rounded-[9px] shadow-sm ring-1 ring-black/5 dark:ring-white/10" />
            <span className="bg-gradient-to-r from-indigo-600 to-violet-500 bg-clip-text text-transparent dark:from-indigo-400 dark:to-violet-400">
              FlipFinder
            </span>
          </span>

          <div className="flex items-center gap-1.5">
            <div className="flex items-center gap-1 rounded-full bg-slate-100 p-1 dark:bg-slate-900">
              <NavLink to="/products" className={linkClass}>
                Products
              </NavLink>
              <NavLink to="/chat" className={linkClass}>
                Chat
              </NavLink>
            </div>
            <button
              onClick={toggleTheme}
              aria-label="Toggle theme"
              className="grid h-9 w-9 place-items-center rounded-full text-slate-500 transition-colors hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800 dark:hover:text-slate-100"
            >
              {theme === 'dark' ? <SunIcon className="h-5 w-5" /> : <MoonIcon className="h-5 w-5" />}
            </button>
          </div>
        </div>
      </nav>

      <main className="mx-auto max-w-app px-4 py-8">
        <Outlet />
      </main>
    </div>
  )
}
