/**
 * Main authenticated layout: Sidebar + Header + content area.
 */
import React, { useState } from 'react'
import { Outlet, useLocation, NavLink } from 'react-router-dom'
import {
  LayoutDashboard, Upload, BookOpen, SlidersHorizontal,
  BarChart2, LineChart, Users, LogOut, ChevronLeft,
  Menu, Bell, ChevronDown, Settings, User as UserIcon,
} from 'lucide-react'
import { clsx } from 'clsx'
import { useAuth } from '../hooks/useAuth'
import { useNavigate } from 'react-router-dom'

// ─── Route label map ────────────────────────────────────────────────────────
const ROUTE_LABELS = {
  '/dashboard':     'Dashboard',
  '/upload':        'Upload Data Guru',
  '/role-reference':'Konversi Jabatan',
  '/preprocessing': 'Preprocessing',
  '/clustering':    'Hasil Clustering',
  '/evaluation':    'Evaluasi',
  '/users':         'Manajemen Pengguna',
}

const NAV_ITEMS = [
  { to: '/dashboard',      label: 'Dashboard',           icon: LayoutDashboard, adminOnly: false },
  { to: '/upload',         label: 'Upload Data Guru',    icon: Upload,           adminOnly: true  },
  { to: '/role-reference', label: 'Konversi Jabatan',    icon: BookOpen,         adminOnly: true  },
  { to: '/preprocessing',  label: 'Preprocessing',       icon: SlidersHorizontal,adminOnly: true  },
  { to: '/clustering',     label: 'Hasil Clustering',    icon: BarChart2,        adminOnly: false },
  { to: '/evaluation',     label: 'Evaluasi',            icon: LineChart,        adminOnly: false },
]

// ─── Sidebar ────────────────────────────────────────────────────────────────
function Sidebar({ collapsed, onToggle }) {
  const { user, isAdmin, logout } = useAuth()
  const navigate = useNavigate()
  const visibleItems = NAV_ITEMS.filter((item) => !item.adminOnly || isAdmin)

  const handleLogout = async () => {
    await logout()
    navigate('/login', { replace: true })
  }

  return (
    <aside
      className={clsx(
        'flex flex-col bg-primary-dark text-white transition-all duration-300 min-h-screen flex-shrink-0',
        collapsed ? 'w-16' : 'w-64'
      )}
    >
      {/* Logo */}
      <div
        className={clsx(
          'flex items-center gap-3 px-4 py-5 border-b border-white/10',
          collapsed && 'justify-center'
        )}
      >
        {!collapsed && (
          <div className="flex flex-col leading-tight min-w-0">
            <span className="text-sm font-bold text-white truncate">Teacher Workload</span>
            <span className="text-xs text-secondary/80">Clustering System</span>
          </div>
        )}
        <button
          onClick={onToggle}
          className={clsx(
            'p-1.5 rounded-lg hover:bg-white/10 transition-colors flex-shrink-0',
            !collapsed && 'ml-auto'
          )}
          title={collapsed ? 'Perlebar' : 'Perkecil'}
        >
          <ChevronLeft
            className={clsx('h-4 w-4 transition-transform', collapsed && 'rotate-180')}
          />
        </button>
      </div>

      {/* Nav items */}
      <nav className="flex-1 py-4 space-y-0.5 px-2">
        {visibleItems.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) =>
              clsx(
                'flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors group relative',
                isActive
                  ? 'bg-primary text-white'
                  : 'text-white/70 hover:bg-white/10 hover:text-white',
                collapsed && 'justify-center'
              )
            }
          >
            {({ isActive }) => (
              <>
                <Icon
                  className={clsx(
                    'h-5 w-5 flex-shrink-0',
                    isActive ? 'text-white' : 'text-white/70 group-hover:text-white'
                  )}
                />
                {!collapsed && <span>{label}</span>}
                {/* Tooltip when collapsed */}
                {collapsed && (
                  <span className="absolute left-full ml-3 whitespace-nowrap rounded-md bg-primary-dark border border-white/20 px-2 py-1 text-xs text-white shadow-lg opacity-0 pointer-events-none group-hover:opacity-100 transition-opacity z-50">
                    {label}
                  </span>
                )}
              </>
            )}
          </NavLink>
        ))}

        {/* Divider */}
        {isAdmin && (
          <div className="border-t border-white/10 my-2" />
        )}

        {/* Users (admin only) — shown at bottom nav */}
        {isAdmin && (
          <NavLink
            to="/users"
            className={({ isActive }) =>
              clsx(
                'flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors group relative',
                isActive
                  ? 'bg-primary text-white'
                  : 'text-white/70 hover:bg-white/10 hover:text-white',
                collapsed && 'justify-center'
              )
            }
          >
            {({ isActive }) => (
              <>
                <Users className={clsx('h-5 w-5 flex-shrink-0', isActive ? 'text-white' : 'text-white/70 group-hover:text-white')} />
                {!collapsed && <span>Manajemen Pengguna</span>}
                {collapsed && (
                  <span className="absolute left-full ml-3 whitespace-nowrap rounded-md bg-primary-dark border border-white/20 px-2 py-1 text-xs text-white shadow-lg opacity-0 pointer-events-none group-hover:opacity-100 transition-opacity z-50">
                    Manajemen Pengguna
                  </span>
                )}
              </>
            )}
          </NavLink>
        )}
      </nav>

      {/* User card at bottom */}
      <div className={clsx('border-t border-white/10 p-3', collapsed && 'flex flex-col items-center gap-2')}>
        {!collapsed && (
          <div className="flex items-center gap-3 px-2 py-1 mb-2">
            <div className="h-8 w-8 rounded-full bg-primary flex items-center justify-center flex-shrink-0">
              <span className="text-xs font-bold text-white uppercase">
                {user?.username?.[0] || '?'}
              </span>
            </div>
            <div className="min-w-0">
              <p className="text-sm font-medium text-white truncate">{user?.username}</p>
              <p className="text-xs text-secondary/80 capitalize">{user?.role}</p>
            </div>
          </div>
        )}
        <button
          onClick={handleLogout}
          className={clsx(
            'flex items-center gap-2 text-sm text-white/70 hover:text-white hover:bg-white/10 rounded-lg px-3 py-2 transition-colors w-full',
            collapsed && 'justify-center'
          )}
          title="Logout"
        >
          <LogOut className="h-4 w-4 flex-shrink-0" />
          {!collapsed && 'Keluar'}
        </button>
      </div>
    </aside>
  )
}

// ─── Header / Topbar ────────────────────────────────────────────────────────
function Header({ collapsed, onToggle }) {
  const { user, isAdmin, logout } = useAuth()
  const navigate = useNavigate()
  const location = useLocation()
  const [dropdown, setDropdown] = useState(false)

  const pageTitle = ROUTE_LABELS[location.pathname] || 'Teacher Workload Clustering'

  const handleLogout = async () => {
    setDropdown(false)
    await logout()
    navigate('/login', { replace: true })
  }

  return (
    <header className="sticky top-0 z-30 flex items-center gap-4 bg-white border-b border-border px-6 h-16 shadow-sm">
      {/* Mobile hamburger */}
      <button
        onClick={onToggle}
        className="lg:hidden p-2 rounded-lg hover:bg-surface transition-colors"
      >
        <Menu className="h-5 w-5 text-primary-dark" />
      </button>

      {/* Page title */}
      <div>
        <h1 className="text-base font-semibold text-primary-dark">{pageTitle}</h1>
      </div>

      {/* Spacer */}
      <div className="flex-1" />

      {/* Account dropdown */}
      <div className="relative">
        <button
          onClick={() => setDropdown((v) => !v)}
          className="flex items-center gap-2 rounded-xl px-3 py-2 hover:bg-surface transition-colors"
        >
          {/* Avatar */}
          <div className="h-8 w-8 rounded-full flex items-center justify-center flex-shrink-0" style={{ backgroundColor: '#406D5A' }}>
            <span className="text-xs font-bold text-white uppercase">
              {user?.username?.[0] || '?'}
            </span>
          </div>
          <div className="hidden sm:block text-left">
            <p className="text-sm font-medium text-primary-dark leading-none">{user?.username}</p>
            <p className="text-xs text-secondary capitalize mt-0.5">{user?.role}</p>
          </div>
          <ChevronDown className={clsx('h-4 w-4 text-secondary transition-transform', dropdown && 'rotate-180')} />
        </button>

        {/* Dropdown menu */}
        {dropdown && (
          <>
            <div
              className="fixed inset-0 z-10"
              onClick={() => setDropdown(false)}
            />
            <div className="absolute right-0 top-full mt-2 w-56 rounded-xl bg-white border border-border shadow-lg z-20 py-1 overflow-hidden">
              {/* User info */}
              <div className="px-4 py-3 border-b border-border">
                <p className="text-sm font-semibold text-primary-dark">{user?.username}</p>
                <p className="text-xs text-secondary capitalize mt-0.5">
                  Role: <span className="font-medium">{user?.role === 'admin' ? 'Administrator' : 'Pengguna'}</span>
                </p>
              </div>

              {/* Admin: manajemen pengguna */}
              {isAdmin && (
                <button
                  onClick={() => { setDropdown(false); navigate('/users') }}
                  className="flex items-center gap-3 w-full px-4 py-2.5 text-sm text-primary-dark hover:bg-surface transition-colors"
                >
                  <Users className="h-4 w-4 text-secondary" />
                  Manajemen Pengguna
                </button>
              )}

              <div className="border-t border-border mt-1" />

              <button
                onClick={handleLogout}
                className="flex items-center gap-3 w-full px-4 py-2.5 text-sm text-red-600 hover:bg-red-50 transition-colors"
              >
                <LogOut className="h-4 w-4" />
                Keluar
              </button>
            </div>
          </>
        )}
      </div>
    </header>
  )
}

// ─── App Layout ─────────────────────────────────────────────────────────────
export default function AppLayout() {
  const [collapsed, setCollapsed] = useState(false)

  return (
    <div className="flex min-h-screen bg-surface">
      <Sidebar collapsed={collapsed} onToggle={() => setCollapsed((v) => !v)} />
      <div className="flex flex-col flex-1 min-w-0">
        <Header collapsed={collapsed} onToggle={() => setCollapsed((v) => !v)} />
        <main className="flex-1 overflow-auto">
          <div className="max-w-7xl mx-auto p-6">
            <Outlet />
          </div>
        </main>
      </div>
    </div>
  )
}
