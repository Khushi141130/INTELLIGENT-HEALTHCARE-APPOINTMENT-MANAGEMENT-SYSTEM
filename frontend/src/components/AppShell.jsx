import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import { LogOut, Menu, Moon, Sun, X } from 'lucide-react'
import { useAuth } from '../context/AuthContext.jsx'
import { useTheme } from '../context/ThemeContext.jsx'
import { Brand } from './Logo.jsx'
import { NAV, ROLE_LABEL } from './nav.js'

function initials(name = '') {
  return name.split(' ').filter(Boolean).slice(0, 2).map((p) => p[0].toUpperCase()).join('')
}

function SidebarContent({ items, onNavigate }) {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  return (
    <div className="flex h-full flex-col">
      <div className="px-5 pb-4 pt-5"><Brand /></div>
      <nav className="flex-1 space-y-1 overflow-y-auto px-3" aria-label="Main">
        {items.map(({ to, label, icon: Icon, end }) => (
          <NavLink key={to} to={to} end={end} onClick={onNavigate}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-semibold transition-colors ${
                isActive
                  ? 'bg-brand-600 text-white shadow-sm'
                  : 'text-brand-900/75 hover:bg-brand-100/70 dark:text-brand-100/80 dark:hover:bg-white/10'}`}>
            <Icon className="h-[18px] w-[18px] shrink-0" /> {label}
          </NavLink>
        ))}
      </nav>
      <div className="m-3 rounded-2xl bg-white/50 p-3 dark:bg-white/5">
        <div className="flex items-center gap-3">
          <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-brand-600 text-sm font-bold text-white">{initials(user?.full_name)}</span>
          <div className="min-w-0">
            <p className="truncate text-sm font-bold">{user?.full_name}</p>
            <p className="muted truncate text-xs">{ROLE_LABEL[user?.role]}</p>
          </div>
        </div>
        <button className="btn-soft mt-3 w-full btn-sm" onClick={() => { logout(); navigate('/login') }}>
          <LogOut className="h-4 w-4" /> Sign out
        </button>
      </div>
    </div>
  )
}

export default function AppShell() {
  const { user } = useAuth()
  const { isDark, toggle } = useTheme()
  const [open, setOpen] = useState(false)
  const location = useLocation()
  const items = NAV[user.role] || []

  useEffect(() => { setOpen(false) }, [location.pathname])

  const current = items.find((i) => (i.end ? location.pathname === i.to : location.pathname.startsWith(i.to)))

  return (
    <div className="app-bg min-h-screen">
      {/* desktop sidebar */}
      <aside className="glass fixed inset-y-3 left-3 z-30 hidden w-64 rounded-3xl lg:block">
        <SidebarContent items={items} />
      </aside>

      {/* mobile drawer */}
      {open && (
        <div className="fixed inset-0 z-40 lg:hidden">
          <div className="absolute inset-0 bg-brand-900/40 backdrop-blur-sm" onClick={() => setOpen(false)} />
          <aside className="glass-strong absolute inset-y-0 left-0 w-72 max-w-[85vw]">
            <button className="btn-ghost btn-sm absolute right-3 top-3 !px-2" onClick={() => setOpen(false)} aria-label="Close menu"><X className="h-4 w-4" /></button>
            <SidebarContent items={items} onNavigate={() => setOpen(false)} />
          </aside>
        </div>
      )}

      <div className="lg:pl-72">
        <header className="sticky top-0 z-20 px-3 pt-3 sm:px-6 lg:px-8">
          <div className="glass flex items-center justify-between gap-3 rounded-2xl px-3 py-2.5 sm:px-4">
            <div className="flex min-w-0 items-center gap-3">
              <button className="btn-ghost !px-2 lg:hidden" onClick={() => setOpen(true)} aria-label="Open menu"><Menu className="h-5 w-5" /></button>
              <p className="truncate text-sm font-bold">{current?.label || 'Jeevan HealthCare'}</p>
            </div>
            <div className="flex items-center gap-2">
              <span className="muted hidden text-sm font-semibold sm:inline">{user.full_name}</span>
              <button className="btn-soft !px-2.5" onClick={toggle} aria-label={isDark ? 'Switch to light mode' : 'Switch to dark mode'}>
                {isDark ? <Sun className="h-[18px] w-[18px]" /> : <Moon className="h-[18px] w-[18px]" />}
              </button>
            </div>
          </div>
        </header>
        <main className="px-3 pb-12 pt-6 sm:px-6 lg:px-8"><Outlet /></main>
      </div>
    </div>
  )
}
