/**
 * Users management page — Admin only.
 * CRUD: add, edit username/password, toggle active, delete.
 */
import React, { useState, useEffect, useCallback, useRef } from 'react'
import {
  UserPlus, Pencil, Trash2, ShieldCheck, ShieldOff,
  KeyRound, AlertCircle, CheckCircle, X, Loader2,
  Search, User as UserIcon,
} from 'lucide-react'
import { clsx } from 'clsx'
import { usersService } from '../services/usersService'
import clusteringService from '../services/clusteringService'
import { Button, Input, Modal, Alert, Spinner } from '../components/ui'
import { useAuth } from '../hooks/useAuth'

// ─── Toast notification ───────────────────────────────────────────────────────
function Toast({ toasts }) {
  return (
    <div className="fixed top-4 right-4 z-50 space-y-2 w-80 pointer-events-none">
      {toasts.map((t) => (
        <div
          key={t.id}
          className={clsx(
            'flex items-start gap-3 rounded-xl border px-4 py-3 shadow-lg bg-white pointer-events-auto text-sm',
            t.type === 'success' ? 'border-green-200' : 'border-red-200'
          )}
        >
          {t.type === 'success'
            ? <CheckCircle className="h-4 w-4 text-green-600 flex-shrink-0 mt-0.5" />
            : <AlertCircle className="h-4 w-4 text-red-500 flex-shrink-0 mt-0.5" />}
          <p className={t.type === 'success' ? 'text-green-800' : 'text-red-700'}>{t.msg}</p>
        </div>
      ))}
    </div>
  )
}

// ─── Form Modal (add / edit) ──────────────────────────────────────────────────
function UserFormModal({ open, onClose, onSave, editUser }) {
  const isEdit = !!editUser
  const [username, setUsername]       = useState('')
  const [password, setPassword]       = useState('')
  const [changePass, setChangePass]   = useState(false)
  const [loading, setLoading]         = useState(false)
  const [err, setErr]                 = useState('')

  useEffect(() => {
    if (open) {
      setUsername(editUser?.username || '')
      setPassword('')
      setChangePass(false)
      setErr('')
    }
  }, [open, editUser])

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!username.trim()) { setErr('Username wajib diisi.'); return }
    if (!isEdit && !password) { setErr('Password wajib diisi.'); return }
    if ((isEdit ? changePass : true) && password && password.length < 6) {
      setErr('Password minimal 6 karakter.')
      return
    }
    setErr(''); setLoading(true)
    try {
      const payload = { username: username.trim(), role: 'user' }
      if (!isEdit) payload.password = password
      if (isEdit && changePass && password) payload.password = password
      await onSave(payload)
      onClose()
    } catch (e) {
      setErr(e?.response?.data?.detail || 'Terjadi kesalahan. Coba lagi.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={isEdit ? 'Edit Akun Pengguna' : 'Tambah Akun Pengguna'}
    >
      {err && (
        <div className="mb-4 flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-700">
          <AlertCircle className="h-4 w-4 flex-shrink-0 mt-0.5" />
          {err}
        </div>
      )}
      <form onSubmit={handleSubmit} className="space-y-4">
        <Input
          label="Username"
          type="text"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          placeholder="Masukkan username"
          autoComplete="off"
          required
        />

        {isEdit ? (
          <div className="space-y-3">
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={changePass}
                onChange={(e) => setChangePass(e.target.checked)}
                className="rounded border-border"
              />
              <span className="text-sm font-medium text-primary-dark">Ubah password</span>
            </label>
            {changePass && (
              <Input
                label="Password Baru"
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Minimal 6 karakter"
                autoComplete="new-password"
              />
            )}
          </div>
        ) : (
          <Input
            label="Password"
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Minimal 6 karakter"
            autoComplete="new-password"
            required
          />
        )}

        <div className="flex justify-end gap-3 pt-2">
          <Button variant="outline" type="button" onClick={onClose} disabled={loading}>
            Batal
          </Button>
          <Button type="submit" loading={loading}>
            {isEdit ? 'Simpan Perubahan' : 'Tambah Pengguna'}
          </Button>
        </div>
      </form>
    </Modal>
  )
}

// ─── Delete confirm modal ─────────────────────────────────────────────────────
function DeleteModal({ open, onClose, onConfirm, user, loading }) {
  return (
    <Modal open={open} onClose={onClose} title="Hapus Akun Pengguna">
      <div className="flex items-start gap-3 mb-5">
        <div className="h-10 w-10 rounded-full bg-red-100 flex items-center justify-center flex-shrink-0">
          <Trash2 className="h-5 w-5 text-red-600" />
        </div>
        <div>
          <p className="text-sm text-primary-dark">
            Yakin ingin menghapus akun{' '}
            <span className="font-semibold">{user?.username}</span>?
          </p>
          <p className="text-xs text-secondary mt-1">
            Tindakan ini tidak dapat dibatalkan. Data akses analisis pengguna ini juga akan dihapus.
          </p>
        </div>
      </div>
      <div className="flex justify-end gap-3">
        <Button variant="outline" onClick={onClose} disabled={loading}>Batal</Button>
        <Button variant="danger" onClick={onConfirm} loading={loading}>Hapus</Button>
      </div>
    </Modal>
  )
}

// ─── Main page ────────────────────────────────────────────────────────────────
export default function UsersPage() {
  const { user: currentUser } = useAuth()
  const [users, setUsers]         = useState([])
  const [loading, setLoading]     = useState(true)
  const [search, setSearch]       = useState('')
  const [toasts, setToasts]       = useState([])

  const [formOpen, setFormOpen]   = useState(false)
  const [editUser, setEditUser]   = useState(null)
  const [delOpen, setDelOpen]     = useState(false)
  const [delUser, setDelUser]     = useState(null)
  const [delLoading, setDelLoad]  = useState(false)
  const [accessUser, setAccessUser] = useState(null)

  const toastId = useRef(0)

  const addToast = (msg, type = 'success') => {
    const id = ++toastId.current
    setToasts((p) => [...p, { id, msg, type }])
    setTimeout(() => setToasts((p) => p.filter((t) => t.id !== id)), 3500)
  }

  const fetchUsers = useCallback(async () => {
    setLoading(true)
    try {
      const res = await usersService.listUsers()
      setUsers(res.data)
    } catch {
      addToast('Gagal memuat daftar pengguna.', 'error')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { fetchUsers() }, [fetchUsers])

  const handleSave = async (payload) => {
    if (editUser) {
      await usersService.updateUser(editUser.id, payload)
      addToast(`Akun "${payload.username}" berhasil diperbarui.`)
    } else {
      await usersService.createUser(payload)
      addToast(`Akun "${payload.username}" berhasil dibuat.`)
    }
    fetchUsers()
  }

  const handleToggleActive = async (u) => {
    try {
      await usersService.updateUser(u.id, { is_active: !u.is_active })
      addToast(`Akun "${u.username}" ${!u.is_active ? 'diaktifkan' : 'dinonaktifkan'}.`)
      fetchUsers()
    } catch {
      addToast('Gagal mengubah status akun.', 'error')
    }
  }

  const handleDelete = async () => {
    setDelLoad(true)
    try {
      await usersService.deleteUser(delUser.id)
      addToast(`Akun "${delUser.username}" berhasil dihapus.`)
      setDelOpen(false)
      fetchUsers()
    } catch (e) {
      addToast(e?.response?.data?.detail || 'Gagal menghapus akun.', 'error')
    } finally {
      setDelLoad(false)
    }
  }

  const filtered = users.filter((u) =>
    u.username.toLowerCase().includes(search.toLowerCase())
  )

  // Non-admin users only (can't manage admin here)
  const displayUsers = filtered.filter((u) => u.role !== 'admin')
  const adminUsers   = filtered.filter((u) => u.role === 'admin')

  return (
    <>
      <Toast toasts={toasts} />

      <div className="space-y-6">
        {/* Header */}
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-xl font-bold text-primary-dark">Manajemen Pengguna</h2>
            <p className="text-sm text-secondary mt-0.5">
              Kelola akun pengguna yang dapat mengakses hasil analisis.
            </p>
          </div>
          <Button
            onClick={() => { setEditUser(null); setFormOpen(true) }}
            className="flex items-center gap-2"
          >
            <UserPlus className="h-4 w-4" />
            Tambah Pengguna
          </Button>
        </div>

        {/* Search */}
        <div className="relative max-w-sm">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-secondary" />
          <input
            type="text"
            placeholder="Cari pengguna..."
            value={search}
            onChange={(e) => setSearch(e.target.value)}
            className="h-10 w-full rounded-lg border border-border bg-white pl-9 pr-3 text-sm text-primary-dark placeholder:text-secondary transition-colors focus:outline-none focus:ring-2 focus:border-primary"
          />
        </div>

        {/* Admin account info */}
        {adminUsers.length > 0 && (
          <div className="rounded-xl border border-border bg-white shadow-sm">
            <div className="px-6 py-4 border-b border-border">
              <h3 className="font-semibold text-primary-dark text-sm flex items-center gap-2">
                <ShieldCheck className="h-4 w-4 text-primary" />
                Akun Administrator
              </h3>
            </div>
            <div className="p-4">
              {adminUsers.map((u) => (
                <div
                  key={u.id}
                  className="flex items-center gap-4 px-4 py-3 rounded-lg bg-surface border border-border"
                >
                  <div className="h-9 w-9 rounded-full flex items-center justify-center flex-shrink-0" style={{ backgroundColor: '#24342E' }}>
                    <span className="text-xs font-bold text-white uppercase">{u.username[0]}</span>
                  </div>
                  <div className="flex-1 min-w-0">
                    <p className="text-sm font-semibold text-primary-dark">{u.username}</p>
                    <p className="text-xs text-secondary">Administrator · Tidak dapat dihapus</p>
                  </div>
                  <span className="text-xs font-medium px-2.5 py-1 rounded-full bg-primary/10 text-primary border border-primary/20">Admin</span>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Users table */}
        <div className="rounded-xl border border-border bg-white shadow-sm">
          <div className="flex items-center justify-between px-6 py-4 border-b border-border">
            <h3 className="font-semibold text-primary-dark text-sm">
              Daftar Pengguna
              <span className="ml-2 text-xs font-normal text-secondary">({displayUsers.length})</span>
            </h3>
          </div>

          {loading ? (
            <div className="flex items-center justify-center py-16">
              <Loader2 className="h-8 w-8 animate-spin text-secondary" />
            </div>
          ) : displayUsers.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-14 gap-3 text-center">
              <div className="h-14 w-14 rounded-2xl flex items-center justify-center bg-surface">
                <UserIcon className="h-7 w-7 text-secondary" />
              </div>
              <p className="font-semibold text-primary-dark">
                {search ? 'Tidak ditemukan' : 'Belum ada pengguna'}
              </p>
              <p className="text-sm text-secondary max-w-xs">
                {search
                  ? `Tidak ada pengguna yang cocok dengan "${search}".`
                  : 'Tambahkan akun pengguna agar dapat mengakses hasil analisis.'}
              </p>
              {!search && (
                <Button
                  size="sm"
                  onClick={() => { setEditUser(null); setFormOpen(true) }}
                  className="mt-1"
                >
                  <UserPlus className="h-4 w-4" /> Tambah Sekarang
                </Button>
              )}
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border bg-surface/60">
                    {['Pengguna', 'Status', 'Dibuat', 'Aksi'].map((h) => (
                      <th
                        key={h}
                        className="px-4 py-3 text-left text-xs font-semibold text-secondary uppercase tracking-wide whitespace-nowrap"
                      >
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {displayUsers.map((u, i) => (
                    <tr
                      key={u.id}
                      className={clsx(
                        'border-b border-border/60 hover:bg-surface/40 transition-colors',
                        i % 2 === 1 && 'bg-surface/20'
                      )}
                    >
                      {/* User info */}
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-3">
                          <div
                            className="h-8 w-8 rounded-full flex items-center justify-center flex-shrink-0"
                            style={{ backgroundColor: u.is_active ? '#406D5A' : '#C3D0C9' }}
                          >
                            <span className="text-xs font-bold text-white uppercase">{u.username[0]}</span>
                          </div>
                          <div>
                            <p className="font-medium text-primary-dark">{u.username}</p>
                            <p className="text-xs text-secondary capitalize">Pengguna</p>
                          </div>
                        </div>
                      </td>

                      {/* Status */}
                      <td className="px-4 py-3">
                        <span
                          className={clsx(
                            'inline-flex items-center gap-1 px-2.5 py-1 rounded-full border text-xs font-medium',
                            u.is_active
                              ? 'text-green-700 bg-green-50 border-green-200'
                              : 'text-gray-500 bg-gray-50 border-gray-200'
                          )}
                        >
                          <span className={clsx('h-1.5 w-1.5 rounded-full', u.is_active ? 'bg-green-500' : 'bg-gray-400')} />
                          {u.is_active ? 'Aktif' : 'Nonaktif'}
                        </span>
                      </td>

                      {/* Created */}
                      <td className="px-4 py-3 text-secondary whitespace-nowrap">
                        {u.created_at
                          ? new Date(u.created_at).toLocaleDateString('id-ID', {
                              day: '2-digit', month: 'short', year: 'numeric',
                            })
                          : '—'}
                      </td>

                      {/* Actions */}
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-1">
                          {/* Manage analysis access */}
                          <button
                            onClick={() => setAccessUser(u)}
                            title="Kelola akses analisis"
                            className="p-2 rounded-lg text-primary hover:bg-surface transition-colors"
                          >
                            <KeyRound className="h-4 w-4" />
                          </button>

                          {/* Edit */}
                          <button
                            onClick={() => { setEditUser(u); setFormOpen(true) }}
                            title="Edit akun"
                            className="p-2 rounded-lg text-secondary hover:bg-surface hover:text-primary-dark transition-colors"
                          >
                            <Pencil className="h-4 w-4" />
                          </button>

                          {/* Toggle active */}
                          <button
                            onClick={() => handleToggleActive(u)}
                            title={u.is_active ? 'Nonaktifkan' : 'Aktifkan'}
                            className={clsx(
                              'p-2 rounded-lg transition-colors',
                              u.is_active
                                ? 'text-yellow-600 hover:bg-yellow-50'
                                : 'text-green-600 hover:bg-green-50'
                            )}
                          >
                            {u.is_active ? <ShieldOff className="h-4 w-4" /> : <ShieldCheck className="h-4 w-4" />}
                          </button>

                          {/* Delete (can't delete self) */}
                          {u.id !== currentUser?.id && (
                            <button
                              onClick={() => { setDelUser(u); setDelOpen(true) }}
                              title="Hapus akun"
                              className="p-2 rounded-lg text-red-400 hover:bg-red-50 hover:text-red-600 transition-colors"
                            >
                              <Trash2 className="h-4 w-4" />
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {/* Modals */}
      <UserFormModal
        open={formOpen}
        onClose={() => setFormOpen(false)}
        onSave={handleSave}
        editUser={editUser}
      />
      <DeleteModal
        open={delOpen}
        onClose={() => setDelOpen(false)}
        onConfirm={handleDelete}
        user={delUser}
        loading={delLoading}
      />
      <UserAccessModal
        user={accessUser}
        open={!!accessUser}
        onClose={() => setAccessUser(null)}
      />
    </>
  )
}

// ─── User Analysis Access Modal ───────────────────────────────────────────────
function UserAccessModal({ user, open, onClose }) {
  const [analyses, setAnalyses] = useState([])
  const [grantedIds, setGrantedIds] = useState(new Set())
  const [loading, setLoading] = useState(false)
  const [busyId, setBusyId] = useState(null)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!open || !user) return
    setLoading(true)
    setError('')
    clusteringService
      .listAvailableAnalyses()
      .then(async (res) => {
        const list = res.data || []
        setAnalyses(list)
        const accessResponses = await Promise.all(
          list.map((a) => clusteringService.listAccess(a.id).catch(() => ({ data: { access: [] } })))
        )
        const nextGranted = new Set()
        list.forEach((a, idx) => {
          const entries = accessResponses[idx]?.data?.access || []
          if (entries.some((e) => e.user_id === user.id)) {
            nextGranted.add(a.id)
          }
        })
        setGrantedIds(nextGranted)
      })
      .catch(() => {
        setError('Gagal memuat daftar akses analisis.')
      })
      .finally(() => setLoading(false))
  }, [open, user])

  const handleGrant = async (analysisId) => {
    setBusyId(analysisId)
    setError('')
    try {
      await clusteringService.grantAccess(analysisId, user.id)
      setGrantedIds((prev) => new Set([...prev, analysisId]))
    } catch {
      setError('Gagal memberikan akses analisis.')
    } finally {
      setBusyId(null)
    }
  }

  const handleRevoke = async (analysisId) => {
    setBusyId(analysisId)
    setError('')
    try {
      await clusteringService.revokeAccess(analysisId, user.id)
      setGrantedIds((prev) => {
        const next = new Set(prev)
        next.delete(analysisId)
        return next
      })
    } catch {
      setError('Gagal mencabut akses analisis.')
    } finally {
      setBusyId(null)
    }
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={user ? `Kelola Akses Analisis — ${user.username}` : 'Kelola Akses Analisis'}
    >
      {loading ? (
        <div className="flex justify-center py-8">
          <Spinner />
        </div>
      ) : (
        <div className="space-y-4">
          {error && <Alert type="error">{error}</Alert>}
          <p className="text-xs text-secondary">
            Pilih analisis yang boleh diakses oleh <strong>{user?.username}</strong> pada halaman Dashboard, Hasil Clustering, dan Evaluasi.
          </p>
          <div className="space-y-2 max-h-72 overflow-y-auto">
            {analyses.map((a) => {
              const hasAccess = grantedIds.has(a.id)
              const isBusy = busyId === a.id
              return (
                <div
                  key={a.id}
                  className="flex items-center justify-between gap-3 p-3 rounded-lg border border-border"
                >
                  <div className="min-w-0">
                    <div className="text-sm font-medium text-primary-dark truncate">{a.name}</div>
                    <div className="text-xs text-secondary truncate">
                      Dataset: {a.dataset_name || '—'} · {a.total_rows ?? '—'} data
                    </div>
                  </div>
                  {hasAccess ? (
                    <Button
                      size="sm"
                      variant="outline"
                      loading={isBusy}
                      onClick={() => handleRevoke(a.id)}
                      className="text-red-600 border-red-300 hover:bg-red-50 flex-shrink-0"
                    >
                      Cabut Akses
                    </Button>
                  ) : (
                    <Button
                      size="sm"
                      loading={isBusy}
                      onClick={() => handleGrant(a.id)}
                      className="flex-shrink-0"
                    >
                      Beri Akses
                    </Button>
                  )}
                </div>
              )
            })}
            {analyses.length === 0 && (
              <p className="text-xs text-secondary text-center py-4">
                Belum ada analisis preprocessing yang selesai untuk dibagikan.
              </p>
            )}
          </div>
        </div>
      )}
    </Modal>
  )
}
