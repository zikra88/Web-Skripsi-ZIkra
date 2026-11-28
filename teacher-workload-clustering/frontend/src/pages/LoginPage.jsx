/**
 * Enhanced Login Page — show/hide password, modern design, responsive.
 */
import React, { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { Eye, EyeOff, BarChart3, BookOpen } from 'lucide-react'
import { useAuth } from '../hooks/useAuth'
import { Button, Alert, Spinner } from '../components/ui'

export default function LoginPage() {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [showPass, setShowPass]   = useState(false)
  const [error, setError]         = useState('')
  const [loading, setLoading]     = useState(false)
  const { login }                 = useAuth()
  const navigate                  = useNavigate()

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!username.trim() || !password) {
      setError('Username dan password wajib diisi.')
      return
    }
    setError('')
    setLoading(true)
    try {
      await login(username.trim(), password)
      navigate('/dashboard', { replace: true })
    } catch (err) {
      const msg =
        err?.response?.data?.detail ||
        err?.response?.data?.error?.message ||
        'Login gagal. Periksa username dan password Anda.'
      setError(msg)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="min-h-screen flex bg-surface">
      {/* ── Left Panel (decorative, hidden on mobile) ── */}
      <div
        className="hidden lg:flex flex-col justify-between w-1/2 p-12"
        style={{ backgroundColor: '#24342E' }}
      >
        {/* Logo top */}
        <div className="flex items-center gap-3">
          <div
            className="h-10 w-10 rounded-xl flex items-center justify-center"
            style={{ backgroundColor: '#406D5A' }}
          >
            <BarChart3 className="h-6 w-6 text-white" />
          </div>
          <span className="text-white font-bold text-lg leading-tight">
            Teacher Workload<br />
            <span className="text-sm font-normal" style={{ color: '#84B39A' }}>Clustering System</span>
          </span>
        </div>

        {/* Center quote */}
        <div>
          <h2 className="text-4xl font-bold text-white leading-tight mb-4">
            Analisis Beban Kerja<br />Guru Secara Cerdas
          </h2>
          <p style={{ color: '#84B39A' }} className="text-base leading-relaxed mb-8">
            Sistem analisis dan pengelompokan beban kerja guru berdasarkan jam
            mengajar dan jam ekuivalen tugas tambahan menggunakan metode
            K-Means Clustering.
          </p>
          <div className="flex gap-4">
            {[
              { label: 'Upload Dataset', desc: 'Excel / CSV' },
              { label: 'Clustering', desc: 'K-Means' },
              { label: 'Evaluasi', desc: 'Silhouette Score' },
            ].map((f) => (
              <div
                key={f.label}
                className="flex-1 rounded-xl p-4"
                style={{ backgroundColor: 'rgba(255,255,255,0.07)' }}
              >
                <p className="text-white font-semibold text-sm">{f.label}</p>
                <p style={{ color: '#84B39A' }} className="text-xs mt-1">{f.desc}</p>
              </div>
            ))}
          </div>
        </div>

        {/* Footer */}
        <p style={{ color: '#84B39A' }} className="text-xs">
          © {new Date().getFullYear()} Teacher Workload Clustering · Sistem Analisis Skripsi
        </p>
      </div>

      {/* ── Right Panel (login form) ── */}
      <div className="flex flex-1 flex-col items-center justify-center px-6 py-12">
        {/* Mobile logo */}
        <div className="flex items-center gap-2 mb-10 lg:hidden">
          <div
            className="h-9 w-9 rounded-xl flex items-center justify-center"
            style={{ backgroundColor: '#406D5A' }}
          >
            <BarChart3 className="h-5 w-5 text-white" />
          </div>
          <span className="font-bold text-primary-dark text-lg">Teacher Workload Clustering</span>
        </div>

        <div className="w-full max-w-sm">
          <div className="mb-8">
            <h1 className="text-2xl font-bold text-primary-dark">Masuk ke Akun</h1>
            <p className="text-sm text-secondary mt-1">
              Silakan masukkan kredensial akun Anda untuk melanjutkan.
            </p>
          </div>

          {error && (
            <Alert type="error" className="mb-5" onClose={() => setError('')}>
              {error}
            </Alert>
          )}

          <form onSubmit={handleSubmit} className="space-y-5" noValidate>
            {/* Username */}
            <div className="flex flex-col gap-1">
              <label className="text-sm font-medium text-primary-dark" htmlFor="username">
                Username
              </label>
              <input
                id="username"
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                placeholder="Masukkan username"
                autoComplete="username"
                autoFocus
                disabled={loading}
                className="h-11 w-full rounded-lg border border-border bg-white px-3 text-sm text-primary-dark placeholder:text-border transition-colors focus:outline-none focus:ring-2 focus:border-primary disabled:opacity-60"
                style={{ '--tw-ring-color': 'rgba(64,109,90,0.25)' }}
              />
            </div>

            {/* Password */}
            <div className="flex flex-col gap-1">
              <label className="text-sm font-medium text-primary-dark" htmlFor="password">
                Password
              </label>
              <div className="relative">
                <input
                  id="password"
                  type={showPass ? 'text' : 'password'}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  placeholder="Masukkan password"
                  autoComplete="current-password"
                  disabled={loading}
                  className="h-11 w-full rounded-lg border border-border bg-white pl-3 pr-11 text-sm text-primary-dark placeholder:text-border transition-colors focus:outline-none focus:ring-2 focus:border-primary disabled:opacity-60"
                />
                <button
                  type="button"
                  onClick={() => setShowPass((v) => !v)}
                  tabIndex={-1}
                  className="absolute right-3 top-1/2 -translate-y-1/2 text-secondary hover:text-primary-dark transition-colors"
                  aria-label={showPass ? 'Sembunyikan password' : 'Tampilkan password'}
                >
                  {showPass ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </div>
            </div>

            {/* Submit */}
            <button
              type="submit"
              disabled={loading}
              className="mt-2 h-11 w-full rounded-lg font-semibold text-white text-sm flex items-center justify-center gap-2 transition-colors disabled:opacity-60 disabled:pointer-events-none"
              style={{ backgroundColor: loading ? '#84B39A' : '#406D5A' }}
            >
              {loading && <Spinner size="sm" className="text-white" />}
              {loading ? 'Memproses...' : 'Masuk'}
            </button>
          </form>

          <p className="text-center text-xs text-secondary mt-8">
            Hubungi administrator untuk mendapatkan akun.
          </p>
        </div>
      </div>
    </div>
  )
}
