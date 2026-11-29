/**
 * Root application router.
 */
import React from 'react'
import { Routes, Route, Navigate } from 'react-router-dom'

import { AuthProvider }                       from './hooks/useAuth'
import { RequireAuth, RedirectIfAuth, RequireAdmin } from './layouts/Guards'
import AppLayout                              from './layouts/AppLayout'
import LoginPage                              from './pages/LoginPage'
import DashboardPage                          from './pages/DashboardPage'
import UsersPage                              from './pages/UsersPage'
import UploadPage                             from './pages/UploadPage'
import RoleReferencePage                      from './pages/RoleReferencePage'
import PreprocessingPage                      from './pages/PreprocessingPage'
import ClusteringPage                         from './pages/ClusteringPage'
import NotFoundPage                           from './pages/NotFoundPage'

export default function App() {
  return (
    <AuthProvider>
      <Routes>
        {/* Public */}
        <Route element={<RedirectIfAuth />}>
          <Route path="/login" element={<LoginPage />} />
        </Route>

        {/* Protected */}
        <Route element={<RequireAuth />}>
          <Route element={<AppLayout />}>
            <Route index element={<Navigate to="/dashboard" replace />} />
            <Route path="/dashboard"  element={<DashboardPage />} />

            {/* Shared (admin + user) */}
            <Route path="/clustering" element={<ClusteringPage />} />
            <Route path="/evaluation" element={<ComingSoon title="Evaluasi" />} />

            {/* Admin-only */}
            <Route element={<RequireAdmin />}>
              <Route path="/upload"         element={<UploadPage />} />
              <Route path="/role-reference" element={<RoleReferencePage />} />
              <Route path="/preprocessing"  element={<PreprocessingPage />} />
              <Route path="/users"          element={<UsersPage />} />
            </Route>
          </Route>
        </Route>

        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </AuthProvider>
  )
}

function ComingSoon({ title }) {
  return (
    <div className="flex flex-col items-center justify-center min-h-[60vh] gap-4 text-center">
      <div className="h-16 w-16 rounded-2xl flex items-center justify-center" style={{ backgroundColor: '#F0F4F2' }}>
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
