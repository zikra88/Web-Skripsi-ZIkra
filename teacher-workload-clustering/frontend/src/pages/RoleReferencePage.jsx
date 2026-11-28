/**
 * Data Konversi Jabatan Tambahan page.
 * Admin-only: manage role references, bulk import, download template.
 */
import React, { useState, useEffect, useCallback, useRef } from 'react'
import {
  Plus, Pencil, Trash2, Upload, Download, Search,
  CheckCircle, AlertCircle, AlertTriangle, X, Loader2,
  BookOpen, ShieldCheck, ShieldOff, FileSpreadsheet,
  RefreshCw, Info,
} from 'lucide-react'
import { clsx } from 'clsx'
import { roleRefService } from '../services/roleRefService'
import { Button, Input, Modal } from '../components/ui'

// ─── Toast ───────────────────────────────────────────────────────────────────
function ToastContainer({ toasts }) {
  return (
    <div className="fixed top-4 right-4 z-50 space-y-2 w-80 pointer-events-none">
      {toasts.map((t) => (
        <div
          key={t.id}
          className={clsx(
            'flex items-start gap-3 rounded-xl border px-4 py-3 shadow-lg bg-white pointer-events-auto text-sm',
            t.type === 'success' ? 'border-green-200'
              : t.type === 'warning' ? 'border-yellow-200'
                : 'border-red-200'
          )}
        >
          {t.type === 'success'
            ? <CheckCircle className="h-4 w-4 text-green-600 flex-shrink-0 mt-0.5" />
            : t.type === 'warning'
              ? <AlertTriangle className="h-4 w-4 text-yellow-600 flex-shrink-0 mt-0.5" />
              : <AlertCircle className="h-4 w-4 text-red-500 flex-shrink-0 mt-0.5" />}
          <p className={
            t.type === 'success' ? 'text-green-800'
              : t.type === 'warning' ? 'text-yellow-800'
                : 'text-red-700'
          }>{t.msg}</p>
        </div>
      ))}
    </div>
  )
}

// ─── Form Modal (Add / Edit) ──────────────────────────────────────────────────
function RoleFormModal({ open, onClose, onSave, editItem }) {
  const isEdit = !!editItem
  const [nama, setNama]       = useState('')
  const [jam, setJam]         = useState('')
  const [ket, setKet]         = useState('')
  const [isActive, setActive] = useState(true)
  const [loading, setLoading] = useState(false)
  const [err, setErr]         = useState('')

  useEffect(() => {
    if (open) {
      setNama(editItem?.nama_jabatan || '')
      setJam(editItem?.jam_ekuivalen !== undefined ? String(editItem.jam_ekuivalen) : '')
      setKet(editItem?.keterangan || '')
      setActive(editItem?.is_active !== false)
      setErr('')
    }
  }, [open, editItem])

  const handleSubmit = async (e) => {
    e.preventDefault()
    if (!nama.trim()) { setErr('Nama jabatan wajib diisi.'); return }
    const jamNum = parseFloat(jam)
    if (jam === '' || isNaN(jamNum)) { setErr('Jam ekuivalen wajib berupa angka.'); return }
    if (jamNum < 0) { setErr('Jam ekuivalen tidak boleh negatif.'); return }
    setErr(''); setLoading(true)
    try {
      await onSave({
        nama_jabatan: nama.trim(),
        jam_ekuivalen: jamNum,
        keterangan: ket.trim() || null,
        is_active: isActive,
      })
      onClose()
    } catch (e) {
      setErr(e?.response?.data?.detail || 'Terjadi kesalahan.')
    } finally {
      setLoading(false)
    }
  }

  return (
    <Modal open={open} onClose={onClose} title={isEdit ? 'Edit Jabatan' : 'Tambah Jabatan'}>
      {err && (
        <div className="mb-4 flex items-start gap-2 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-sm text-red-700">
          <AlertCircle className="h-4 w-4 flex-shrink-0 mt-0.5" />
          {err}
        </div>
      )}
      <form onSubmit={handleSubmit} className="space-y-4">
        <Input
          label="Nama Jabatan"
          value={nama}
          onChange={(e) => setNama(e.target.value)}
          placeholder="Contoh: Wali Kelas"
          required
        />
        <div className="flex flex-col gap-1">
          <label className="text-sm font-medium text-primary-dark">
            Jam Ekuivalen <span className="text-secondary font-normal">(jam/minggu)</span>
          </label>
          <input
            type="number"
            step="0.5"
            min="0"
            value={jam}
            onChange={(e) => setJam(e.target.value)}
            placeholder="Contoh: 2"
            className="h-10 w-full rounded-lg border border-border bg-white px-3 text-sm text-primary-dark placeholder:text-border focus:outline-none focus:ring-2 focus:border-primary"
          />
        </div>
        <div className="flex flex-col gap-1">
          <label className="text-sm font-medium text-primary-dark">
            Keterangan <span className="text-secondary font-normal">(opsional)</span>
          </label>
          <textarea
            value={ket}
            onChange={(e) => setKet(e.target.value)}
            placeholder="Keterangan tambahan..."
            rows={2}
            className="w-full rounded-lg border border-border bg-white px-3 py-2 text-sm text-primary-dark placeholder:text-border focus:outline-none focus:ring-2 focus:border-primary resize-none"
          />
        </div>
        {isEdit && (
          <label className="flex items-center gap-2 cursor-pointer">
            <input
              type="checkbox"
              checked={isActive}
              onChange={(e) => setActive(e.target.checked)}
              className="rounded border-border"
            />
            <span className="text-sm font-medium text-primary-dark">Status Aktif</span>
          </label>
        )}
        <div className="flex justify-end gap-3 pt-2">
          <Button variant="outline" type="button" onClick={onClose} disabled={loading}>Batal</Button>
          <Button type="submit" loading={loading}>
            {isEdit ? 'Simpan Perubahan' : 'Tambah Jabatan'}
          </Button>
        </div>
      </form>
    </Modal>
  )
}

// ─── Delete Confirm Modal ─────────────────────────────────────────────────────
function DeleteModal({ open, onClose, onConfirm, item, loading }) {
  return (
    <Modal open={open} onClose={onClose} title="Nonaktifkan / Hapus Jabatan">
      <div className="flex items-start gap-3 mb-5">
        <div className="h-10 w-10 rounded-full bg-yellow-100 flex items-center justify-center flex-shrink-0">
          <AlertTriangle className="h-5 w-5 text-yellow-600" />
        </div>
        <div>
          <p className="text-sm text-primary-dark">
            Nonaktifkan jabatan <strong>{item?.nama_jabatan}</strong>?
          </p>
          <p className="text-xs text-secondary mt-1">
            Data akan dinonaktifkan (soft delete) agar riwayat analisis sebelumnya tetap aman.
            Data nonaktif tidak digunakan pada preprocessing baru.
          </p>
        </div>
      </div>
      <div className="flex justify-end gap-3">
        <Button variant="outline" onClick={onClose} disabled={loading}>Batal</Button>
        <Button variant="danger" onClick={onConfirm} loading={loading}>Nonaktifkan</Button>
      </div>
    </Modal>
  )
}

// ─── Import Preview Modal ─────────────────────────────────────────────────────
function ImportPreviewModal({ open, onClose, previewData, onConfirm, loading }) {
  const [skipConflicts, setSkipConflicts] = useState(true)

  if (!previewData) return null

  const { valid_rows = [], invalid_rows = [], conflict_count = 0, total_rows = 0 } = previewData

  // Build rows to submit (include conflict handling preference)
  const rowsToSubmit = valid_rows.map((r) => ({
    ...r,
    overwrite_conflict: r.is_conflict ? !skipConflicts : false,
  }))

  return (
    <Modal open={open} onClose={onClose} title="Preview Import Referensi Jabatan">
      <div className="space-y-5" style={{ maxHeight: '70vh', overflowY: 'auto' }}>
        {/* Summary */}
        <div className="grid grid-cols-3 gap-3">
          {[
            { label: 'Total Baris', val: total_rows },
            { label: 'Valid', val: valid_rows.length, color: 'text-green-700' },
            { label: 'Tidak Valid', val: invalid_rows.length, color: 'text-red-600' },
          ].map(({ label, val, color }) => (
            <div key={label} className="rounded-lg border border-border bg-surface p-3 text-center">
              <p className="text-xs text-secondary">{label}</p>
              <p className={clsx('text-xl font-bold mt-0.5', color || 'text-primary-dark')}>{val}</p>
            </div>
          ))}
        </div>

        {/* Conflict handling */}
        {conflict_count > 0 && (
          <div className="rounded-xl border border-yellow-200 bg-yellow-50 p-4">
            <p className="text-sm font-semibold text-yellow-800 flex items-center gap-2 mb-2">
              <AlertTriangle className="h-4 w-4" />
              {conflict_count} jabatan sudah terdaftar
            </p>
            <label className="flex items-center gap-2 cursor-pointer">
              <input
                type="checkbox"
                checked={skipConflicts}
                onChange={(e) => setSkipConflicts(e.target.checked)}
                className="rounded"
              />
              <span className="text-sm text-yellow-800">
                Lewati jabatan yang sudah ada (tidak menimpa data lama)
              </span>
            </label>
          </div>
        )}

        {/* Valid rows table */}
        {valid_rows.length > 0 && (
          <div>
            <p className="text-sm font-semibold text-primary-dark mb-2">Data Valid ({valid_rows.length})</p>
            <div className="overflow-auto rounded-xl border border-border" style={{ maxHeight: 240 }}>
              <table className="w-full text-xs">
                <thead>
                  <tr className="bg-surface border-b border-border">
                    <th className="px-3 py-2 text-left text-secondary font-semibold">Nama Jabatan</th>
                    <th className="px-3 py-2 text-left text-secondary font-semibold">Jam Ekuivalen</th>
                    <th className="px-3 py-2 text-left text-secondary font-semibold">Keterangan</th>
                    <th className="px-3 py-2 text-left text-secondary font-semibold">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {valid_rows.map((r, i) => (
                    <tr key={i} className={clsx('border-b border-border/60', i % 2 === 1 && 'bg-surface/40')}>
                      <td className="px-3 py-2 font-medium text-primary-dark">{r.nama_jabatan}</td>
                      <td className="px-3 py-2 text-primary-dark">{r.jam_ekuivalen}</td>
                      <td className="px-3 py-2 text-secondary">{r.keterangan || '—'}</td>
                      <td className="px-3 py-2">
                        {r.is_conflict ? (
                          <span className="text-yellow-700 bg-yellow-50 border border-yellow-200 px-1.5 py-0.5 rounded-full text-xs">
                            Konflik
                          </span>
                        ) : (
                          <span className="text-green-700 bg-green-50 border border-green-200 px-1.5 py-0.5 rounded-full text-xs">
                            Baru
                          </span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Invalid rows */}
        {invalid_rows.length > 0 && (
          <div>
            <p className="text-sm font-semibold text-red-600 mb-2">Data Tidak Valid ({invalid_rows.length})</p>
            <div className="rounded-xl border border-red-200 bg-red-50 overflow-auto" style={{ maxHeight: 180 }}>
              <table className="w-full text-xs">
                <thead>
                  <tr className="border-b border-red-200">
                    <th className="px-3 py-2 text-left text-red-700">Baris</th>
                    <th className="px-3 py-2 text-left text-red-700">Nama Jabatan</th>
                    <th className="px-3 py-2 text-left text-red-700">Kesalahan</th>
                  </tr>
                </thead>
                <tbody>
                  {invalid_rows.map((r, i) => (
                    <tr key={i} className="border-b border-red-100">
                      <td className="px-3 py-2 text-red-700 font-mono">{r.row}</td>
                      <td className="px-3 py-2 text-red-700">{r.nama_jabatan}</td>
                      <td className="px-3 py-2 text-red-700">{r.errors?.join(', ')}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}

        {/* Actions */}
        <div className="flex justify-end gap-3 pt-2 border-t border-border sticky bottom-0 bg-white pb-1">
          <Button variant="outline" onClick={onClose} disabled={loading}>Batal</Button>
          <Button
            onClick={() => onConfirm(rowsToSubmit, skipConflicts)}
            loading={loading}
            disabled={valid_rows.length === 0}
          >
            Import {valid_rows.length} Data
          </Button>
        </div>
      </div>
    </Modal>
  )
}

// ─── Main Page ────────────────────────────────────────────────────────────────
export default function RoleReferencePage() {
  const [refs, setRefs]             = useState([])
  const [loading, setLoading]       = useState(true)
  const [search, setSearch]         = useState('')
  const [filterActive, setFilter]   = useState('all') // 'all' | 'active' | 'inactive'

  // Form modal
  const [formOpen, setFormOpen]     = useState(false)
  const [editItem, setEditItem]     = useState(null)

  // Delete modal
  const [delOpen, setDelOpen]       = useState(false)
  const [delItem, setDelItem]       = useState(null)
  const [delLoading, setDelLoad]    = useState(false)

  // Import
  const fileInputRef                = useRef()
  const [importLoading, setImport]  = useState(false)
  const [previewData, setPreview]   = useState(null)
  const [previewOpen, setPreviewOpen] = useState(false)
  const [confirmLoading, setConfirmLoad] = useState(false)

  // Toasts
  const [toasts, setToasts]         = useState([])
  const toastId                     = useRef(0)

  const addToast = (msg, type = 'success') => {
    const id = ++toastId.current
    setToasts((p) => [...p, { id, msg, type }])
    setTimeout(() => setToasts((p) => p.filter((t) => t.id !== id)), 4000)
  }

  const fetchRefs = useCallback(async () => {
    setLoading(true)
    try {
      const res = await roleRefService.list(true) // include inactive
      setRefs(res.data)
    } catch {
      addToast('Gagal memuat data referensi.', 'error')
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { fetchRefs() }, [fetchRefs])

  // ── Filter + search ──
  const filtered = refs.filter((r) => {
    const matchSearch = r.nama_jabatan.toLowerCase().includes(search.toLowerCase())
    const matchFilter =
      filterActive === 'all' ? true
        : filterActive === 'active' ? r.is_active
          : !r.is_active
    return matchSearch && matchFilter
  })

  // ── Save (create or update) ──
  const handleSave = async (payload) => {
    if (editItem) {
      await roleRefService.update(editItem.id, payload)
      addToast(`Jabatan "${payload.nama_jabatan}" berhasil diperbarui.`)
    } else {
      await roleRefService.create(payload)
      addToast(`Jabatan "${payload.nama_jabatan}" berhasil ditambahkan.`)
    }
    fetchRefs()
  }

  // ── Delete (soft) ──
  const handleDelete = async () => {
    setDelLoad(true)
    try {
      await roleRefService.delete(delItem.id, false)
      addToast(`Jabatan "${delItem.nama_jabatan}" dinonaktifkan.`, 'warning')
      setDelOpen(false)
      fetchRefs()
    } catch (e) {
      addToast(e?.response?.data?.detail || 'Gagal menonaktifkan jabatan.', 'error')
    } finally {
      setDelLoad(false)
    }
  }

  // ── Toggle active ──
  const handleToggle = async (item) => {
    try {
      await roleRefService.update(item.id, { is_active: !item.is_active })
      addToast(`Jabatan "${item.nama_jabatan}" ${!item.is_active ? 'diaktifkan' : 'dinonaktifkan'}.`,
        !item.is_active ? 'success' : 'warning')
      fetchRefs()
    } catch (e) {
      addToast(e?.response?.data?.detail || 'Gagal mengubah status.', 'error')
    }
  }

  // ── Import flow ──
  const handleImportFile = async (e) => {
    const f = e.target.files?.[0]
    if (!f) return
    e.target.value = ''
    setImport(true)
    try {
      const res = await roleRefService.importPreview(f)
      setPreview(res.data)
      setPreviewOpen(true)
    } catch (err) {
      addToast(err?.response?.data?.detail || 'Gagal membaca file referensi.', 'error')
    } finally {
      setImport(false)
    }
  }

  const handleImportConfirm = async (rows, skipConflicts) => {
    setConfirmLoad(true)
    try {
      const res = await roleRefService.importConfirm(rows, skipConflicts)
      const { inserted, updated, skipped } = res.data
      addToast(`Import selesai: +${inserted} baru, ${updated} diperbarui, ${skipped} dilewati.`)
      setPreviewOpen(false)
      setPreview(null)
      fetchRefs()
    } catch (e) {
      addToast(e?.response?.data?.detail || 'Gagal mengimpor data.', 'error')
    } finally {
      setConfirmLoad(false)
    }
  }

  // ── Download template ──
  const handleDownloadTemplate = async () => {
    try {
      const res = await roleRefService.downloadTemplate()
      const url = URL.createObjectURL(new Blob([res.data]))
      const a = document.createElement('a')
      a.href = url
      a.download = 'template_konversi_jabatan.xlsx'
      a.click()
      URL.revokeObjectURL(url)
    } catch {
      addToast('Gagal mengunduh template.', 'error')
    }
  }

  const activeCount   = refs.filter((r) => r.is_active).length
  const inactiveCount = refs.filter((r) => !r.is_active).length

  return (
    <>
      <ToastContainer toasts={toasts} />

      <div className="space-y-6">
        {/* Page header */}
        <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
          <div>
            <h2 className="text-xl font-bold text-primary-dark">Data Konversi Jabatan Tambahan</h2>
            <p className="text-sm text-secondary mt-0.5">
              Kelola referensi nama jabatan dan jam ekuivalen yang digunakan pada proses preprocessing.
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <button
              onClick={handleDownloadTemplate}
              className="flex items-center gap-2 px-3 py-2 rounded-lg border border-border text-sm text-secondary hover:bg-surface hover:text-primary-dark transition-colors"
            >
              <Download className="h-4 w-4" />
              Template Excel
            </button>
            <button
              onClick={() => fileInputRef.current?.click()}
              disabled={importLoading}
              className="flex items-center gap-2 px-3 py-2 rounded-lg border border-border text-sm text-secondary hover:bg-surface hover:text-primary-dark transition-colors disabled:opacity-60"
            >
              {importLoading
                ? <Loader2 className="h-4 w-4 animate-spin" />
                : <Upload className="h-4 w-4" />}
              Upload Referensi
            </button>
            <input
              ref={fileInputRef}
              type="file"
              accept=".xlsx,.xls"
              className="hidden"
              onChange={handleImportFile}
            />
            <Button
              onClick={() => { setEditItem(null); setFormOpen(true) }}
              className="flex items-center gap-2"
            >
              <Plus className="h-4 w-4" />
              Tambah Jabatan
            </Button>
          </div>
        </div>

        {/* Info banner */}
        <div className="rounded-xl border border-border bg-white shadow-sm p-4 flex items-start gap-3">
          <Info className="h-5 w-5 flex-shrink-0 mt-0.5" style={{ color: '#406D5A' }} />
          <div className="text-sm">
            <p className="font-medium text-primary-dark">Panduan Konversi Jabatan</p>
            <p className="text-secondary mt-0.5">
              Nilai jam ekuivalen harus sesuai dengan ketentuan penelitian. Jabatan yang tidak terdaftar di sini
              akan dianggap tidak memiliki beban ekuivalen pada tahap preprocessing.
              Aktifkan atau nonaktifkan jabatan untuk mengontrol mana yang digunakan.
            </p>
          </div>
        </div>

        {/* Stats row */}
        <div className="grid grid-cols-3 gap-4">
          {[
            { label: 'Total Jabatan', val: refs.length, color: 'bg-primary' },
            { label: 'Aktif', val: activeCount, color: 'bg-secondary' },
            { label: 'Nonaktif', val: inactiveCount, color: 'bg-border' },
          ].map(({ label, val, color }) => (
            <div key={label} className="rounded-xl border border-border bg-white shadow-sm p-4 flex items-center gap-3">
              <div className={clsx('h-9 w-9 rounded-lg flex items-center justify-center flex-shrink-0', color)}>
                <BookOpen className="h-4 w-4 text-white" />
              </div>
              <div>
                <p className="text-xs text-secondary">{label}</p>
                <p className="text-xl font-bold text-primary-dark">{val}</p>
              </div>
            </div>
          ))}
        </div>

        {/* Search & filter */}
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative flex-1 min-w-[200px] max-w-sm">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-secondary" />
            <input
              type="text"
              placeholder="Cari nama jabatan..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="h-10 w-full rounded-lg border border-border bg-white pl-9 pr-3 text-sm text-primary-dark placeholder:text-secondary focus:outline-none focus:ring-2 focus:border-primary"
            />
          </div>
          <div className="flex rounded-lg border border-border overflow-hidden text-sm">
            {[
              { key: 'all',      label: 'Semua' },
              { key: 'active',   label: 'Aktif' },
              { key: 'inactive', label: 'Nonaktif' },
            ].map(({ key, label }) => (
              <button
                key={key}
                onClick={() => setFilter(key)}
                className={clsx(
                  'px-4 py-2 font-medium transition-colors',
                  filterActive === key
                    ? 'bg-primary text-white'
                    : 'bg-white text-secondary hover:bg-surface'
                )}
              >
                {label}
              </button>
            ))}
          </div>
          <button
            onClick={fetchRefs}
            className="p-2 rounded-lg border border-border text-secondary hover:bg-surface hover:text-primary-dark transition-colors"
            title="Refresh"
          >
            <RefreshCw className="h-4 w-4" />
          </button>
        </div>

        {/* Table */}
        <div className="rounded-xl border border-border bg-white shadow-sm">
          <div className="flex items-center justify-between px-6 py-4 border-b border-border">
            <h3 className="font-semibold text-primary-dark text-sm">
              Daftar Referensi Jabatan
              <span className="ml-2 text-xs font-normal text-secondary">({filtered.length})</span>
            </h3>
          </div>

          {loading ? (
            <div className="flex justify-center py-16">
              <Loader2 className="h-8 w-8 animate-spin text-secondary" />
            </div>
          ) : filtered.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-14 gap-3 text-center">
              <div className="h-14 w-14 rounded-2xl flex items-center justify-center bg-surface">
                <BookOpen className="h-7 w-7 text-secondary" />
              </div>
              <p className="font-semibold text-primary-dark">
                {search || filterActive !== 'all' ? 'Tidak ditemukan' : 'Belum ada data referensi'}
              </p>
              <p className="text-sm text-secondary max-w-xs">
                {search
                  ? `Tidak ada jabatan yang cocok dengan "${search}".`
                  : filterActive !== 'all'
                    ? 'Tidak ada jabatan dengan status ini.'
                    : 'Tambahkan jabatan atau upload file referensi Excel untuk memulai.'}
              </p>
              {!search && filterActive === 'all' && (
                <div className="flex gap-2 mt-1">
                  <Button size="sm" onClick={() => { setEditItem(null); setFormOpen(true) }}>
                    <Plus className="h-4 w-4" /> Tambah
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => fileInputRef.current?.click()}>
                    <Upload className="h-4 w-4" /> Upload Excel
                  </Button>
                </div>
              )}
            </div>
          ) : (
            <div
              className="overflow-auto"
              style={{ maxHeight: 560 }}
            >
              <table className="w-full text-sm">
                <thead className="sticky top-0 z-10">
                  <tr className="border-b border-border bg-surface/95 backdrop-blur-sm">
                    {['No', 'Nama Jabatan', 'Jam Ekuivalen', 'Keterangan', 'Status', 'Dibuat', 'Aksi'].map((h) => (
                      <th key={h} className="px-4 py-3 text-left text-xs font-semibold text-secondary uppercase tracking-wide whitespace-nowrap">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {filtered.map((item, i) => (
                    <tr
                      key={item.id}
                      className={clsx(
                        'border-b border-border/60 hover:bg-surface/40 transition-colors',
                        i % 2 === 1 && 'bg-surface/20',
                        !item.is_active && 'opacity-60'
                      )}
                    >
                      <td className="px-4 py-3 text-secondary text-xs">{i + 1}</td>
                      <td className="px-4 py-3 font-medium text-primary-dark">
                        {item.nama_jabatan}
                        {!item.is_active && (
                          <span className="ml-2 text-xs text-gray-400">(nonaktif)</span>
                        )}
                      </td>
                      <td className="px-4 py-3 font-mono font-semibold text-primary-dark">
                        {item.jam_ekuivalen}
                      </td>
                      <td className="px-4 py-3 text-secondary max-w-[200px]">
                        <span className="block truncate" title={item.keterangan || ''}>
                          {item.keterangan || <span className="text-border italic">—</span>}
                        </span>
                      </td>
                      <td className="px-4 py-3">
                        <span className={clsx(
                          'inline-flex items-center gap-1 px-2.5 py-1 rounded-full border text-xs font-medium',
                          item.is_active
                            ? 'text-green-700 bg-green-50 border-green-200'
                            : 'text-gray-500 bg-gray-50 border-gray-200'
                        )}>
                          <span className={clsx('h-1.5 w-1.5 rounded-full', item.is_active ? 'bg-green-500' : 'bg-gray-400')} />
                          {item.is_active ? 'Aktif' : 'Nonaktif'}
                        </span>
                      </td>
                      <td className="px-4 py-3 text-secondary whitespace-nowrap text-xs">
                        {item.created_at
                          ? new Date(item.created_at).toLocaleDateString('id-ID', { day: '2-digit', month: 'short', year: 'numeric' })
                          : '—'}
                      </td>
                      <td className="px-4 py-3">
                        <div className="flex items-center gap-1">
                          <button
                            onClick={() => { setEditItem(item); setFormOpen(true) }}
                            title="Edit"
                            className="p-2 rounded-lg text-secondary hover:bg-surface hover:text-primary-dark transition-colors"
                          >
                            <Pencil className="h-4 w-4" />
                          </button>
                          <button
                            onClick={() => handleToggle(item)}
                            title={item.is_active ? 'Nonaktifkan' : 'Aktifkan'}
                            className={clsx(
                              'p-2 rounded-lg transition-colors',
                              item.is_active
                                ? 'text-yellow-600 hover:bg-yellow-50'
                                : 'text-green-600 hover:bg-green-50'
                            )}
                          >
                            {item.is_active
                              ? <ShieldOff className="h-4 w-4" />
                              : <ShieldCheck className="h-4 w-4" />}
                          </button>
                          <button
                            onClick={() => { setDelItem(item); setDelOpen(true) }}
                            title="Nonaktifkan / Hapus"
                            className="p-2 rounded-lg text-red-400 hover:bg-red-50 hover:text-red-600 transition-colors"
                          >
                            <Trash2 className="h-4 w-4" />
                          </button>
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
      <RoleFormModal
        open={formOpen}
        onClose={() => setFormOpen(false)}
        onSave={handleSave}
        editItem={editItem}
      />
      <DeleteModal
        open={delOpen}
        onClose={() => setDelOpen(false)}
        onConfirm={handleDelete}
        item={delItem}
        loading={delLoading}
      />
      <ImportPreviewModal
        open={previewOpen}
        onClose={() => { setPreviewOpen(false); setPreview(null) }}
        previewData={previewData}
        onConfirm={handleImportConfirm}
        loading={confirmLoading}
      />
    </>
  )
}
