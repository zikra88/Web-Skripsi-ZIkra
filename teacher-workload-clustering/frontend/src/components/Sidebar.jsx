/**
 * Sidebar navigation — responsive, role-aware.
 */
import React, { useState } from 'react'
import { NavLink, useNavigate } from 'react-router-dom'
import { clsx } from 'clsx'
import {
  LayoutDashboard,
  Upload,
  RefreshCw,
  SlidersHorizontal,
  BarChart2,
  LineChart,
  Users,
  LogOut,
  ChevronLeft,
  BookOpen,
} from 'lucide-react'
import { useAuth } from '../hooks/useAuth'

const NAV_ITEMS = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard, adminOnly: false },
  { to: '/upload', label: 'Upload Data Guru', icon: Upload, adminOnly: true },
  { to: '/role-reference', label: 'Konversi Jabatan', icon: BookOpen, adminOnly: true },
  { to: '/preprocessing', label: 'Preprocessing', icon: SlidersHorizontal, adminOnly: true },
  { to: '/clustering', label: 'Hasil Clustering', icon: BarChart2, adminOnly: false },
  { to: '/evaluation', label: 'Evaluasi', icon: LineChart, adminOnly: false },
  { to: '/users', label: 'Manajemen Akun', icon: Users, adminOnly: true },
]

export default function Sidebar() {
  const { user, isAdmin, logout } = useAuth()
  const navigate = useNavigate()
  const [collapsed, setCollapsed] = useState(false)

  const handleLogout = async () => {
    await logout()
    navigate('/login')
  }

  const visibleItems = NAV_ITEMS.filter((item) => !item.adminOnly || isAdmin)

  return (
    <aside
      className={clsx(
        'flex flex-col bg-primary-dark text-white transition-all duration-300 min-h-screen',
        collapsed ? 'w-16' : 'w-64'
      )}
    >
      {/* Logo */}
      <div className={clsx('flex items-center gap-3 px-4 py-5 border-b border-white/10', collapsed && 'justify-center')}>
        {!collapsed && (
          <div className="flex flex-col leading-tight">
            <span className="text-sm font-bold text-white">Clustering</span>
            <span className="text-xs text-secondary/80">Beban Kerja Guru</span>
          </div>
        )}
        <button
          onClick={() => setCollapsed(!collapsed)}
          className="ml-auto p-1.5 rounded-lg hover:bg-white/10 transition-colors"
          title={collapsed ? 'Expand' : 'Collapse'}
        >
          <ChevronLeft
            className={clsx('h-4 w-4 transition-transform', collapsed && 'rotate-180')}
          />
        </button>
      </div>

      {/* Nav */}
      <nav className="flex-1 py-4 space-y-1 px-2">
        {visibleItems.map(({ to, label, icon: Icon }) => (
          <NavLink
            key={to}
            to={to}
            className={({ isActive }) =>
              clsx(
                'flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors',
                isActive
                  ? 'bg-primary text-white'
                  : 'text-white/70 hover:bg-white/10 hover:text-white',
                collapsed && 'justify-center'
              )
            }
            title={collapsed ? label : undefined}
          >
            <Icon className="h-5 w-5 flex-shrink-0" />
            {!collapsed && <span>{label}</span>}
          </NavLink>
        ))}
      </nav>

      {/* User info + logout */}
      <div className={clsx('border-t border-white/10 p-4', collapsed && 'flex flex-col items-center gap-2')}>
        {!collapsed && (
          <div className="mb-3">
            <p className="text-sm font-medium text-white truncate">{user?.username}</p>
            <p className="text-xs text-secondary/80 capitalize">{user?.role}</p>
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
          {!collapsed && 'Logout'}
        </button>
      </div>
    </aside>
  )
}
