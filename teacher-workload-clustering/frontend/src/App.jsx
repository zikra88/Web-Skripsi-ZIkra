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
import EvaluationPage                         from './pages/EvaluationPage'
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
            <Route path="/evaluation" element={<EvaluationPage />} />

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
