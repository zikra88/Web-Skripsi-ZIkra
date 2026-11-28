/**
 * Root application router.
 */
import React from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'

import { AuthProvider } from './hooks/useAuth'
import { RequireAuth, RedirectIfAuth, RequireAdmin } from './layouts/Guards'
import AppLayout      from './layouts/AppLayout'
import LoginPage      from './pages/LoginPage'
import DashboardPage  from './pages/DashboardPage'
import UsersPage      from './pages/UsersPage'
import NotFoundPage   from './pages/NotFoundPage'

export default function App() {
  return (
    <AuthProvider>
      <Routes>
        {/* Public — redirect to dashboard if already logged in */}
        <Route element={<RedirectIfAuth />}>
          <Route path="/login" element={<LoginPage />} />
        </Route>

        {/* Protected — requires authentication */}
        <Route element={<RequireAuth />}>
          <Route element={<AppLayout />}>
            <Route index element={<Navigate to="/dashboard" replace />} />
            <Route path="/dashboard" element={<DashboardPage />} />

            {/* Shared pages (admin + user) */}
            <Route path="/clustering"  element={<ComingSoon title="Hasil Clustering" />} />
            <Route path="/evaluation"  element={<ComingSoon title="Evaluasi" />} />

            {/* Admin-only routes */}
            <Route element={<RequireAdmin />}>
              <Route path="/upload"         element={<ComingSoon title="Upload Data Guru" />} />
              <Route path="/role-reference" element={<ComingSoon title="Konversi Jabatan" />} />
              <Route path="/preprocessing"  element={<ComingSoon title="Preprocessing" />} />
              <Route path="/users"          element={<UsersPage />} />
            </Route>
          </Route>
        </Route>

        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </AuthProvider>
  )
}

/** Temporary placeholder for pages not yet built */
function ComingSoon({ title }) {
  return (
    <div className="flex flex-col items-center justify-center min-h-[60vh] gap-4 text-center">
      <div
        className="h-16 w-16 rounded-2xl flex items-center justify-center"
        style={{ backgroundColor: '#F0F4F2' }}
      >
        <span className="text-3xl">🚧</span>
      </div>
      <div>
        <h2 className="text-xl font-bold text-primary-dark">{title}</h2>
        <p className="text-sm text-secondary mt-1 max-w-xs">
          Halaman ini akan dikembangkan pada tahap berikutnya.
        </p>
      </div>
    </div>
  )
}
