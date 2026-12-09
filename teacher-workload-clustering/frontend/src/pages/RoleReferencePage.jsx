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

// ─── Category Metadata ────────────────────────────────────────────────────────
const CATEGORY_META = {
  jabatan_khusus: {
    label: 'Jabatan Khusus',
    badgeClass: 'bg-indigo-50 text-indigo-700 border-indigo-200',
    desc: '12 jam/minggu (tidak terkena batas maksimal 6 jam)',
  },
  guru_wali: {
    label: 'Guru Wali',
    badgeClass: 'bg-teal-50 text-teal-700 border-teal-200',
    desc: '2 jam/minggu (terpisah dari Wali Kelas, tidak terkena batas 6 jam)',
  },
  jabatan_lainnya: {
    label: 'Jabatan Lainnya',
    badgeClass: 'bg-slate-100 text-slate-700 border-slate-200',
    desc: 'Akumulasi dibatasi maksimal 6 jam/minggu',
  },
  gpk_khusus: {
    label: 'GPK (Khusus)',
    badgeClass: 'bg-amber-50 text-amber-800 border-amber-200',
    desc: '6 jam khusus Guru Pendidikan Khusus (perlu verifikasi Admin)',
  },
}

function CategoryBadge({ kategori, posisiDetail }) {
  const meta = kategori ? CATEGORY_META[kategori] : null
  if (!meta) {
    return (
      <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-full border text-xs font-medium bg-red-50 text-red-700 border-red-200">
        <AlertTriangle className="h-3 w-3" />
        Perlu Tinjau
      </span>
    )
  }
  return (
    <div className="flex flex-wrap items-center gap-1">
      <span className={clsx('inline-flex items-center px-2.5 py-1 rounded-full border text-xs font-medium whitespace-nowrap', meta.badgeClass)}>
        {meta.label}
      </span>
      {kategori === 'gpk_khusus' && posisiDetail === 'gpk_verified' && (
        <span className="inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-medium bg-green-50 text-green-700 border border-green-200">
          Terverifikasi
        </span>
      )}
    </div>
  )
}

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
  const [nama, setNama]             = useState('')
  const [jam, setJam]               = useState('')
  const [kategori, setKategori]     = useState('')
  const [posisiDetail, setPosisiDetail] = useState('')
  const [gpkVerified, setGpkVerified] = useState(false)
  const [ket, setKet]               = useState('')
  const [isActive, setActive]       = useState(true)
  const [loading, setLoading]       = useState(false)
  const [err, setErr]               = useState('')

  useEffect(() => {
    if (open) {
      setNama(editItem?.nama_jabatan || '')
      setJam(editItem?.jam_ekuivalen !== undefined ? String(editItem.jam_ekuivalen) : '')
      setKategori(editItem?.kategori_jabatan || '')
      setPosisiDetail(editItem?.posisi_detail === 'gpk_verified' ? '' : (editItem?.posisi_detail || ''))
      setGpkVerified(editItem?.posisi_detail === 'gpk_verified')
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
      const finalPosisiDetail =
        kategori === 'gpk_khusus' && gpkVerified
          ? 'gpk_verified'
          : (posisiDetail.trim() || null)
      await onSave({
        nama_jabatan: nama.trim(),
        jam_ekuivalen: jamNum,
        kategori_jabatan: kategori || null,
        posisi_detail: finalPosisiDetail,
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
            Kategori Jabatan
          </label>
          <select
            value={kategori}
            onChange={(e) => setKategori(e.target.value)}
            className="h-10 w-full rounded-lg border border-border bg-white px-3 text-sm text-primary-dark focus:outline-none focus:ring-2 focus:border-primary"
          >
            <option value="">Otomatis / Belum Diklasifikasikan</option>
            <option value="jabatan_khusus">Jabatan Khusus (12 jam, tanpa batas 6 jam)</option>
            <option value="guru_wali">Guru Wali (2 jam, terpisah dari Wali Kelas)</option>
            <option value="jabatan_lainnya">Jabatan Tambahan Lainnya (batas maks. 6 jam)</option>
            <option value="gpk_khusus">GPK — Guru Pembimbing Khusus (perlu verifikasi)</option>
          </select>
          {kategori && CATEGORY_META[kategori] && (
            <p className="text-xs text-secondary">{CATEGORY_META[kategori].desc}</p>
          )}
        </div>
        {kategori === 'gpk_khusus' && (
          <label className="flex items-start gap-2.5 rounded-lg border border-amber-200 bg-amber-50/60 p-3 cursor-pointer">
            <input
              type="checkbox"
              checked={gpkVerified}
              onChange={(e) => setGpkVerified(e.target.checked)}
              className="mt-0.5 rounded border-amber-300"
            />
            <span className="text-xs text-amber-900 leading-relaxed">
              <strong>Verifikasi Kelayakan GPK</strong> — Centang jika guru pada jabatan ini memenuhi syarat sebagai Guru Pendidikan Khusus (Permendikdasmen 11/2025 Pasal 15 ayat 2) sehingga memperoleh 6 jam ekuivalen.
            </span>
          </label>
        )}
        <Input
          label="Posisi Detail (Nama Normalisasi)"
          value={posisiDetail}
          onChange={(e) => setPosisiDetail(e.target.value)}
          placeholder="Contoh: Kepala Laboratorium"
          disabled={kategori === 'gpk_khusus' && gpkVerified}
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
                    <th className="px-3 py-2 text-left text-secondary font-semibold">Kategori Jabatan</th>
                    <th className="px-3 py-2 text-left text-secondary font-semibold">Posisi Detail</th>
                    <th className="px-3 py-2 text-left text-secondary font-semibold">Keterangan</th>
                    <th className="px-3 py-2 text-left text-secondary font-semibold">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {valid_rows.map((r, i) => (
                    <tr key={i} className={clsx('border-b border-border/60', i % 2 === 1 && 'bg-surface/40')}>
                      <td className="px-3 py-2 font-medium text-primary-dark">{r.nama_jabatan}</td>
                      <td className="px-3 py-2 text-primary-dark">{r.jam_ekuivalen}</td>
                      <td className="px-3 py-2">
                        <CategoryBadge kategori={r.kategori_jabatan} posisiDetail={r.posisi_detail} />
                      </td>
                      <td className="px-3 py-2 text-primary-dark">{r.posisi_detail || '—'}</td>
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
  const [filterCategory, setFilterCategory] = useState('all') // 'all' | 'jabatan_khusus' | 'guru_wali' | 'jabatan_lainnya' | 'gpk_khusus' | 'unclassified'

  // Form modal
  const [formOpen, setFormOpen]     = useState(false)
  const [editItem, setEditItem]     = useState(null)

  // Delete modal
  const [delOpen, setDelOpen]       = useState(false)
  const [delItem, setDelItem]       = useState(null)
  const [delLoading, setDelLoad]    = useState(false)

  // Bulk selection & modal
  const [selectedIds, setSelectedIds] = useState(new Set())
  const [bulkAction, setBulkAction]   = useState(null) // 'deactivate' | 'delete' | null
  const [bulkLoading, setBulkLoading] = useState(false)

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
      const validIds = new Set(res.data.map((r) => r.id))
      setSelectedIds((prev) => new Set([...prev].filter((id) => validIds.has(id))))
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
    const matchCategory =
      filterCategory === 'all' ? true
        : filterCategory === 'unclassified' ? !r.kategori_jabatan
          : r.kategori_jabatan === filterCategory
    return matchSearch && matchFilter && matchCategory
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

  // ── Bulk selection & delete/deactivate ──
  const allFilteredSelected =
    filtered.length > 0 && filtered.every((item) => selectedIds.has(item.id))

  const toggleSelectAll = () => {
    if (allFilteredSelected) {
      setSelectedIds((prev) => {
        const next = new Set(prev)
        filtered.forEach((item) => next.delete(item.id))
        return next
      })
    } else {
      setSelectedIds((prev) => {
        const next = new Set(prev)
        filtered.forEach((item) => next.add(item.id))
        return next
      })
    }
  }

  const toggleSelectOne = (id) => {
    setSelectedIds((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const handleBulkConfirm = async () => {
    if (!bulkAction || selectedIds.size === 0) return
    const isHardDelete = bulkAction === 'delete'
    setBulkLoading(true)
    try {
      const res = await roleRefService.bulkDelete(Array.from(selectedIds), isHardDelete)
      const count = res.data?.affected ?? selectedIds.size
      addToast(
        isHardDelete
          ? `${count} jabatan berhasil dihapus permanen.`
          : `${count} jabatan berhasil dinonaktifkan.`,
        isHardDelete ? 'success' : 'warning'
      )
      setBulkAction(null)
      setSelectedIds(new Set())
      fetchRefs()
    } catch (e) {
      addToast(
        e?.response?.data?.detail ||
          (isHardDelete ? 'Gagal menghapus jabatan terpilih.' : 'Gagal menonaktifkan jabatan terpilih.'),
        'error'
      )
    } finally {
      setBulkLoading(false)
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

  const activeCount       = refs.filter((r) => r.is_active).length
  const inactiveCount     = refs.filter((r) => !r.is_active).length
  const unclassifiedCount = refs.filter((r) => r.is_active && !r.kategori_jabatan).length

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
            <p className="font-medium text-primary-dark">Panduan Konversi &amp; Kategori Jabatan</p>
            <p className="text-secondary mt-0.5">
              Perhitungan Jam Ekuivalen menggunakan rumus{' '}
              <code className="px-1.5 py-0.5 rounded bg-surface text-primary-dark text-xs font-mono">
                HE_total = HE_khusus + HE_guru_wali + min(6, HE_lainnya)
              </code>
              . Jabatan Khusus (12 jam) dan Guru Wali (2 jam, terpisah dari Wali Kelas) tidak terkena batas 6 jam,
              sedangkan akumulasi Jabatan Tambahan Lainnya dibatasi maksimal 6 jam.
            </p>
          </div>
        </div>

        {unclassifiedCount > 0 && (
          <div className="rounded-xl border border-amber-200 bg-amber-50 p-4 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-start gap-3">
              <AlertTriangle className="h-5 w-5 text-amber-600 flex-shrink-0 mt-0.5" />
              <div className="text-sm text-amber-900">
                <p className="font-semibold">
                  {unclassifiedCount} jabatan aktif belum memiliki kategori
                </p>
                <p className="text-xs text-amber-800 mt-0.5">
                  Tinjau dan tentukan kategori jabatan tersebut agar perhitungan jam ekuivalen pada tahap preprocessing dapat berjalan.
                </p>
              </div>
            </div>
            <button
              onClick={() => setFilterCategory(filterCategory === 'unclassified' ? 'all' : 'unclassified')}
              className="px-3 py-1.5 rounded-lg border border-amber-300 bg-white text-xs font-medium text-amber-900 hover:bg-amber-100 transition-colors"
            >
              {filterCategory === 'unclassified' ? 'Tampilkan Semua' : 'Filter Perlu Tinjau'}
            </button>
          </div>
        )}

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
          <select
            value={filterCategory}
            onChange={(e) => setFilterCategory(e.target.value)}
            aria-label="Filter kategori jabatan"
            className="h-10 rounded-lg border border-border bg-white px-3 text-sm text-primary-dark focus:outline-none focus:ring-2 focus:border-primary"
          >
            <option value="all">Semua Kategori</option>
            <option value="jabatan_khusus">Jabatan Khusus</option>
            <option value="guru_wali">Guru Wali</option>
            <option value="jabatan_lainnya">Jabatan Lainnya</option>
            <option value="gpk_khusus">GPK (Khusus)</option>
            <option value="unclassified">Perlu Tinjau ({unclassifiedCount})</option>
          </select>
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
          <div className="flex flex-wrap items-center justify-between gap-3 px-6 py-4 border-b border-border">
            <h3 className="font-semibold text-primary-dark text-sm">
              Daftar Referensi Jabatan
              <span className="ml-2 text-xs font-normal text-secondary">({filtered.length})</span>
            </h3>
            {selectedIds.size > 0 && (
              <div className="flex flex-wrap items-center gap-2">
                <span className="text-xs font-medium text-primary-dark bg-surface px-2.5 py-1 rounded-md border border-border">
                  {selectedIds.size} dipilih
                </span>
                <Button
                  size="sm"
                  variant="outline"
                  onClick={() => setBulkAction('deactivate')}
                  className="border-amber-300 text-amber-800 hover:bg-amber-50"
                >
                  <ShieldOff className="h-3.5 w-3.5" />
                  Nonaktifkan
                </Button>
                <Button
                  size="sm"
                  variant="danger"
                  onClick={() => setBulkAction('delete')}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                  Hapus Permanen
                </Button>
                <button
                  onClick={() => setSelectedIds(new Set())}
                  className="text-xs text-secondary hover:text-primary-dark px-2 py-1"
                >
                  Batal
                </button>
              </div>
            )}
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
                    <th className="px-4 py-3 w-10">
                      <input
                        type="checkbox"
                        checked={allFilteredSelected}
                        onChange={toggleSelectAll}
                        aria-label="Pilih semua jabatan"
                        className="h-4 w-4 rounded border-border text-primary focus:ring-primary cursor-pointer"
                      />
                    </th>
                    {['No', 'Nama Jabatan', 'Jam Ekuivalen', 'Kategori Jabatan', 'Posisi Detail', 'Keterangan', 'Status', 'Dibuat', 'Aksi'].map((h) => (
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
                        !item.is_active && 'opacity-60',
                        selectedIds.has(item.id) && 'bg-primary/5'
                      )}
                    >
                      <td className="px-4 py-3">
                        <input
                          type="checkbox"
                          checked={selectedIds.has(item.id)}
                          onChange={() => toggleSelectOne(item.id)}
                          aria-label={`Pilih ${item.nama_jabatan}`}
                          className="h-4 w-4 rounded border-border text-primary focus:ring-primary cursor-pointer"
                        />
                      </td>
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
                      <td className="px-4 py-3">
                        <CategoryBadge kategori={item.kategori_jabatan} posisiDetail={item.posisi_detail} />
                      </td>
                      <td className="px-4 py-3 text-primary-dark">
                        {item.posisi_detail && item.posisi_detail !== 'gpk_verified'
                          ? item.posisi_detail
                          : <span className="text-border italic">—</span>}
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
      <Modal
        open={!!bulkAction}
        onClose={() => { if (!bulkLoading) setBulkAction(null) }}
        title={bulkAction === 'delete' ? 'Hapus Permanen Jabatan Terpilih' : 'Nonaktifkan Jabatan Terpilih'}
        maxWidth="max-w-md"
      >
        <div className="space-y-4">
          <p className="text-sm text-primary-dark">
            {bulkAction === 'delete' ? (
              <>
                Apakah Anda yakin ingin <strong>menghapus permanen</strong>{' '}
                <strong>{selectedIds.size}</strong> jabatan terpilih dari database?
              </>
            ) : (
              <>
                Apakah Anda yakin ingin <strong>menonaktifkan</strong>{' '}
                <strong>{selectedIds.size}</strong> jabatan terpilih?
              </>
            )}
          </p>
          <p className="text-xs text-secondary">
            {bulkAction === 'delete'
              ? 'Tindakan ini tidak dapat dibatalkan. Data yang dihapus permanen tidak dapat dikembalikan.'
              : 'Data nonaktif tidak akan digunakan pada preprocessing baru, tetapi riwayat analisis sebelumnya tetap aman.'}
          </p>
          <div className="flex justify-end gap-2 pt-2 border-t border-border">
            <Button
              variant="outline"
              size="sm"
              onClick={() => setBulkAction(null)}
              disabled={bulkLoading}
            >
              Batal
            </Button>
            <Button
              variant={bulkAction === 'delete' ? 'danger' : 'primary'}
              size="sm"
              loading={bulkLoading}
              onClick={handleBulkConfirm}
            >
              {bulkAction === 'delete' ? `Hapus Permanen (${selectedIds.size})` : `Nonaktifkan (${selectedIds.size})`}
            </Button>
          </div>
        </div>
      </Modal>
    </>
  )
}
