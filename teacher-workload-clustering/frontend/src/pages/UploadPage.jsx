/**
 * Upload Data Guru page — drag & drop, validate, preview, save, history.
 */
import React, { useState, useEffect, useRef, useCallback } from 'react'
import { useNavigate } from 'react-router-dom'
import {
  Upload, FileSpreadsheet, X, CheckCircle, AlertCircle,
  AlertTriangle, ChevronDown, Eye, Trash2, ArrowRight,
  RefreshCw, FileUp, Info, Loader2, Database,
} from 'lucide-react'
import { clsx } from 'clsx'
import { datasetService } from '../services/datasetService'
import { Button, Modal, Spinner } from '../components/ui'

// ─── Helpers ─────────────────────────────────────────────────────────────────
const fmtBytes = (b) => {
  if (!b) return '—'
  if (b < 1024) return `${b} B`
  if (b < 1024 * 1024) return `${(b / 1024).toFixed(1)} KB`
  return `${(b / (1024 * 1024)).toFixed(2)} MB`
}
const fmtDate = (d) =>
  d ? new Date(d).toLocaleDateString('id-ID', { day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }) : '—'

// ─── Toast ───────────────────────────────────────────────────────────────────
function ToastContainer({ toasts }) {
  return (
    <div className="fixed top-4 right-4 z-50 space-y-2 w-80 pointer-events-none">
      {toasts.map((t) => (
        <div
          key={t.id}
          className={clsx(
            'flex items-start gap-3 rounded-xl border px-4 py-3 shadow-lg bg-white pointer-events-auto text-sm animate-fade-in',
            t.type === 'success' ? 'border-green-200' : t.type === 'warning' ? 'border-yellow-200' : 'border-red-200'
          )}
        >
          {t.type === 'success' ? <CheckCircle className="h-4 w-4 text-green-600 flex-shrink-0 mt-0.5" />
            : t.type === 'warning' ? <AlertTriangle className="h-4 w-4 text-yellow-600 flex-shrink-0 mt-0.5" />
              : <AlertCircle className="h-4 w-4 text-red-500 flex-shrink-0 mt-0.5" />}
          <p className={t.type === 'success' ? 'text-green-800' : t.type === 'warning' ? 'text-yellow-800' : 'text-red-700'}>{t.msg}</p>
        </div>
      ))}
    </div>
  )
}

// ─── Drop Zone ───────────────────────────────────────────────────────────────
function DropZone({ onFile, loading }) {
  const [drag, setDrag] = useState(false)
  const inputRef = useRef()

  const handleFiles = (files) => {
    const f = files?.[0]
    if (!f) return
    const ext = f.name.split('.').pop().toLowerCase()
    if (!['xlsx', 'xls'].includes(ext)) {
      alert('Hanya file .xlsx dan .xls yang diizinkan.')
      return
    }
    onFile(f)
  }

  return (
    <div
      onDragOver={(e) => { e.preventDefault(); setDrag(true) }}
      onDragLeave={() => setDrag(false)}
      onDrop={(e) => { e.preventDefault(); setDrag(false); handleFiles(e.dataTransfer.files) }}
      onClick={() => !loading && inputRef.current?.click()}
      className={clsx(
        'flex flex-col items-center justify-center gap-4 rounded-2xl border-2 border-dashed cursor-pointer transition-all py-14 px-8',
        drag ? 'border-primary bg-primary/5 scale-[1.01]' : 'border-border hover:border-primary/50 hover:bg-surface',
        loading && 'opacity-60 cursor-not-allowed'
      )}
    >
      <div className="h-16 w-16 rounded-2xl flex items-center justify-center" style={{ backgroundColor: '#F0F4F2' }}>
        {loading ? <Loader2 className="h-8 w-8 animate-spin" style={{ color: '#406D5A' }} /> : <FileUp className="h-8 w-8" style={{ color: '#406D5A' }} />}
      </div>
      <div className="text-center">
        <p className="font-semibold text-primary-dark">
          {loading ? 'Memproses file...' : 'Seret & letakkan file di sini'}
        </p>
        <p className="text-sm text-secondary mt-1">atau klik untuk memilih file</p>
        <p className="text-xs text-secondary mt-2">Format: <span className="font-medium">.xlsx, .xls</span> · Maks. 50 MB</p>
      </div>
      <input
        ref={inputRef}
        type="file"
        accept=".xlsx,.xls"
        className="hidden"
        onChange={(e) => handleFiles(e.target.files)}
        disabled={loading}
      />
    </div>
  )
}

// ─── Validation badge ─────────────────────────────────────────────────────────
function VBadge({ ok, label }) {
  return (
    <span className={clsx('inline-flex items-center gap-1 text-xs px-2 py-0.5 rounded-full border font-medium',
      ok ? 'text-green-700 bg-green-50 border-green-200' : 'text-red-700 bg-red-50 border-red-200'
    )}>
      {ok ? <CheckCircle className="h-3 w-3" /> : <X className="h-3 w-3" />}
      {label}
    </span>
  )
}

// ─── Preview Table ────────────────────────────────────────────────────────────
function PreviewTable({ columns, rows }) {
  if (!columns || !rows) return null

  return (
    <div
      className="w-full overflow-auto rounded-xl border border-border"
      style={{ maxHeight: 'calc(90vh - 165px)' }}
    >
      <table className="text-xs border-collapse w-full">
        <thead className="sticky top-0 z-10">
          <tr>
            <th className="px-3 py-2.5 bg-primary-dark text-white text-center font-semibold whitespace-nowrap border-r border-white/20 w-10">#</th>
            {columns.map((col) => (
              <th key={col} className="px-3 py-2.5 bg-primary-dark text-white text-left font-semibold whitespace-nowrap border-r border-white/20" title={col}>
                {col}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, ri) => (
            <tr key={ri} className={ri % 2 === 0 ? 'bg-white' : 'bg-surface/40'}>
              <td className="px-3 py-2 text-secondary border-r border-border/60 text-center w-10">{ri + 1}</td>
              {columns.map((col) => {
                const val = row[col] !== null && row[col] !== undefined ? String(row[col]) : ''
                return (
                  <td
                    key={col}
                    className="px-3 py-2 text-primary-dark border-r border-border/60 max-w-[260px] truncate cursor-default"
                    title={val.length > 30 ? val : undefined}
                  >
                    {val || <span className="text-border italic">—</span>}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

// ─── Main Page ────────────────────────────────────────────────────────────────
export default function UploadPage() {
  const navigate = useNavigate()

  // State: upload flow
  const [file, setFile]               = useState(null)
  const [validating, setValidating]   = useState(false)
  const [validation, setValidation]   = useState(null)   // server response
  const [selectedSheet, setSelectedSheet] = useState(null)
  const [sheetLoading, setSheetLoad]  = useState(false)
  const [saving, setSaving]           = useState(false)
  const [savedDataset, setSavedDataset] = useState(null)

  // State: preview modal
  const [previewOpen, setPreviewOpen]  = useState(false)
  const [previewData, setPreviewData]  = useState(null)
  const [previewLoading, setPreviewLoad] = useState(false)
  const [previewDatasetId, setPreviewDsId] = useState(null)

  // State: history
  const [history, setHistory]         = useState([])
  const [historyLoad, setHistoryLoad] = useState(true)
  const [deleteTarget, setDeleteTarget] = useState(null)
  const [deleting, setDeleting]       = useState(false)

  // Toasts
  const [toasts, setToasts]           = useState([])
  const toastId = useRef(0)
  const addToast = (msg, type = 'success') => {
    const id = ++toastId.current
    setToasts((p) => [...p, { id, msg, type }])
    setTimeout(() => setToasts((p) => p.filter((t) => t.id !== id)), 4000)
  }

  const fetchHistory = useCallback(async () => {
    setHistoryLoad(true)
    try {
      const res = await datasetService.listDatasets()
      setHistory(res.data.items || [])
    } catch {
      // silent
    } finally {
      setHistoryLoad(false)
    }
  }, [])

  useEffect(() => { fetchHistory() }, [fetchHistory])

  // ── File selected → auto validate ──
  const handleFile = async (f) => {
    setFile(f)
    setValidation(null)
    setSavedDataset(null)
    setValidating(true)
    try {
      const res = await datasetService.validate(f)
      const data = res.data
      setValidation(data)
      setSelectedSheet(data.selected_sheet)
    } catch (e) {
      const msg = e?.response?.data?.detail || 'Gagal memvalidasi file.'
      addToast(msg, 'error')
      setFile(null)
    } finally {
      setValidating(false)
    }
  }

  // ── Sheet change ──
  const handleSheetChange = async (sheet) => {
    if (!validation || sheet === selectedSheet) return
    setSelectedSheet(sheet)
    setSheetLoad(true)
    try {
      const res = await datasetService.validateSheet(validation.tmp_filename, sheet)
      setValidation((prev) => ({ ...prev, ...res.data, selected_sheet: sheet }))
    } catch (e) {
      addToast(e?.response?.data?.detail || 'Gagal memuat sheet.', 'error')
    } finally {
      setSheetLoad(false)
    }
  }

  // ── Reset ──
  const handleReset = () => {
    setFile(null)
    setValidation(null)
    setSelectedSheet(null)
    setSavedDataset(null)
  }

  // ── Save dataset ──
  const handleSave = async () => {
    if (!validation) return
    setSaving(true)
    try {
      const res = await datasetService.save({
        tmpFilename: validation.tmp_filename,
        originalFilename: validation.original_filename,
        sheetName: selectedSheet,
        rowCount: validation.row_count,
        columnCount: validation.column_count,
      })
      setSavedDataset(res.data)
      addToast(`Dataset "${res.data.filename_original}" berhasil disimpan.`)
      fetchHistory()
      handleReset()
    } catch (e) {
      addToast(e?.response?.data?.detail || 'Gagal menyimpan dataset.', 'error')
    } finally {
      setSaving(false)
    }
  }

  // ── Open preview ──
  const handleOpenPreview = async (dsId) => {
    setPreviewDsId(dsId)
    setPreviewOpen(true)
    setPreviewLoad(true)
    setPreviewData(null)
    try {
      const res = await datasetService.previewDataset(dsId)
      setPreviewData(res.data)
    } catch (e) {
      addToast(e?.response?.data?.detail || 'Gagal memuat preview.', 'error')
      setPreviewOpen(false)
    } finally {
      setPreviewLoad(false)
    }
  }

  // ── Delete dataset ──
  const handleDeleteDataset = async () => {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      await datasetService.deleteDataset(deleteTarget.id)
      addToast(`Dataset "${deleteTarget.filename_original}" berhasil dihapus.`)
      setDeleteTarget(null)
      fetchHistory()
    } catch (e) {
      addToast(e?.response?.data?.detail || 'Gagal menghapus dataset.', 'error')
    } finally {
      setDeleting(false)
    }
  }

  const isValid = validation?.is_valid
  const hasWarnings = validation?.validation?.warnings?.length > 0

  return (
    <>
      <ToastContainer toasts={toasts} />

      <div className="space-y-6">
        {/* Page header */}
        <div>
          <h2 className="text-xl font-bold text-primary-dark">Upload Data Guru</h2>
          <p className="text-sm text-secondary mt-0.5">
            Unggah dataset guru dalam format Excel (.xlsx / .xls) sebagai sumber data penelitian K-Means Clustering.
          </p>
        </div>

        {/* Upload card */}
        <div className="rounded-xl border border-border bg-white shadow-sm p-6 space-y-6">
          {!file ? (
            <DropZone onFile={handleFile} loading={validating} />
          ) : (
            <>
              {/* File info bar */}
              <div className="flex items-center gap-4 p-4 rounded-xl bg-surface border border-border">
                <FileSpreadsheet className="h-9 w-9 flex-shrink-0" style={{ color: '#406D5A' }} />
                <div className="flex-1 min-w-0">
                  <p className="font-semibold text-primary-dark truncate">{file.name}</p>
                  <p className="text-xs text-secondary mt-0.5">{fmtBytes(file.size)}</p>
                </div>
                <button
                  onClick={handleReset}
                  className="p-2 rounded-lg text-secondary hover:bg-border/40 hover:text-red-500 transition-colors"
                  title="Ganti file"
                >
                  <X className="h-5 w-5" />
                </button>
              </div>

              {validating && (
                <div className="flex items-center gap-3 text-sm text-secondary">
                  <Loader2 className="h-5 w-5 animate-spin text-primary" />
                  Memvalidasi file...
                </div>
              )}

              {validation && !validating && (
                <>
                  {/* Sheet selector */}
                  {validation.sheet_names?.length > 1 && (
                    <div className="flex flex-col gap-1">
                      <label className="text-sm font-medium text-primary-dark">Worksheet</label>
                      <div className="flex items-center gap-3">
                        <select
                          value={selectedSheet}
                          onChange={(e) => handleSheetChange(e.target.value)}
                          className="h-10 rounded-lg border border-border bg-white px-3 text-sm text-primary-dark focus:outline-none focus:ring-2 focus:border-primary"
                          disabled={sheetLoading}
                        >
                          {validation.sheet_names.map((s) => (
                            <option key={s} value={s}>{s}</option>
                          ))}
                        </select>
                        {sheetLoading && <Loader2 className="h-4 w-4 animate-spin text-secondary" />}
                      </div>
                    </div>
                  )}

                  {/* Validation status */}
                  <div className="rounded-xl border p-5 space-y-4"
                    style={{ borderColor: isValid ? '#84B39A' : '#fca5a5', backgroundColor: isValid ? '#f0faf4' : '#fff5f5' }}>
                    <div className="flex items-center gap-3">
                      {isValid
                        ? <CheckCircle className="h-6 w-6 text-green-600 flex-shrink-0" />
                        : <AlertCircle className="h-6 w-6 text-red-500 flex-shrink-0" />}
                      <div>
                        <p className="font-semibold text-primary-dark">
                          {isValid ? 'File valid dan siap disimpan' : 'File tidak memenuhi persyaratan'}
                        </p>
                        <p className="text-xs text-secondary mt-0.5">
                          Sheet: <strong>{selectedSheet}</strong> · {validation.row_count} baris · {validation.column_count} kolom
                        </p>
                      </div>
                    </div>

                    {/* Required columns */}
                    <div className="flex flex-wrap gap-2">
                      {['Nama Guru SMA', 'Nama Sekolah SMA', 'Jumlah Jam Mengajar/Minggu', 'Jabatan Tambahan'].map((col) => (
                        <VBadge
                          key={col}
                          ok={validation.validation?.found_required?.includes(col)}
                          label={col}
                        />
                      ))}
                    </div>

                    {/* Missing */}
                    {validation.validation?.missing_required?.length > 0 && (
                      <div className="text-xs text-red-700 bg-red-50 rounded-lg p-3 border border-red-200">
                        <strong>Kolom wajib tidak ditemukan:</strong>{' '}
                        {validation.validation.missing_required.join(', ')}
                      </div>
                    )}

                    {/* Warnings */}
                    {validation.validation?.warnings?.length > 0 && (
                      <div className="space-y-1">
                        {validation.validation.warnings.map((w, i) => (
                          <div key={i} className="flex items-start gap-2 text-xs text-yellow-800">
                            <AlertTriangle className="h-3.5 w-3.5 mt-0.5 flex-shrink-0 text-yellow-600" />
                            {w}
                          </div>
                        ))}
                      </div>
                    )}
                  </div>

                  {/* Summary cards */}
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                    {[
                      { label: 'Jumlah Baris', val: validation.row_count },
                      { label: 'Jumlah Kolom', val: validation.column_count },
                      { label: 'Total Nilai Kosong', val: validation.validation?.total_nulls ?? '—' },
                      { label: 'Baris Bermasalah', val: validation.validation?.rows_with_missing ?? '—' },
                    ].map(({ label, val }) => (
                      <div key={label} className="rounded-lg border border-border bg-surface p-3 text-center">
                        <p className="text-xs text-secondary">{label}</p>
                        <p className="text-lg font-bold text-primary-dark mt-0.5">{val}</p>
                      </div>
                    ))}
                  </div>

                  {/* Action buttons */}
                  <div className="flex flex-wrap items-center gap-3 pt-2">
                    <Button
                      onClick={handleSave}
                      loading={saving}
                      disabled={!isValid || saving}
                      className="flex items-center gap-2"
                    >
                      <Upload className="h-4 w-4" />
                      Simpan Dataset
                    </Button>
                    <Button variant="outline" onClick={handleReset} disabled={saving}>
                      Ganti File
                    </Button>
                    {!isValid && (
                      <span className="text-xs text-red-600 flex items-center gap-1">
                        <AlertCircle className="h-3.5 w-3.5" />
                        Perbaiki kolom wajib sebelum menyimpan
                      </span>
                    )}
                  </div>
                </>
              )}
            </>
          )}
        </div>

        {/* Preview of current file (before saving) — columns list */}
        {validation && !validating && (
          <div className="rounded-xl border border-border bg-white shadow-sm p-6 space-y-4">
            <h3 className="font-semibold text-primary-dark flex items-center gap-2">
              <Eye className="h-4 w-4 text-secondary" />
              Kolom Dataset
            </h3>
            <div className="flex flex-wrap gap-2">
              {validation.columns?.map((col) => (
                <span
                  key={col}
                  className="text-xs px-2.5 py-1 rounded-full border font-medium"
                  style={{
                    borderColor: validation.validation?.found_required?.includes(col) ? '#84B39A' : '#C3D0C9',
                    backgroundColor: validation.validation?.found_required?.includes(col) ? '#f0faf4' : '#f9fafb',
                    color: validation.validation?.found_required?.includes(col) ? '#24342E' : '#6b7280',
                  }}
                >
                  {col}
                </span>
              ))}
            </div>
            <p className="text-xs text-secondary">
              <span className="inline-block h-2 w-2 rounded-full bg-green-400 mr-1" />kolom wajib &nbsp;
              <span className="inline-block h-2 w-2 rounded-full bg-border mr-1" />kolom tambahan
            </p>
          </div>
        )}

        {/* Upload history */}
        <div className="rounded-xl border border-border bg-white shadow-sm">
          <div className="flex items-center justify-between px-6 py-4 border-b border-border">
            <h3 className="font-semibold text-primary-dark">Riwayat Upload Dataset</h3>
            <button
              onClick={fetchHistory}
              className="text-secondary hover:text-primary-dark transition-colors p-1 rounded"
              title="Refresh"
            >
              <RefreshCw className="h-4 w-4" />
            </button>
          </div>

          {historyLoad ? (
            <div className="flex justify-center py-12">
              <Loader2 className="h-7 w-7 animate-spin text-secondary" />
            </div>
          ) : history.length === 0 ? (
            <div className="flex flex-col items-center justify-center py-14 gap-3 text-center">
              <div className="h-14 w-14 rounded-2xl flex items-center justify-center bg-surface">
                <Database className="h-7 w-7 text-secondary" />
              </div>
              <p className="font-semibold text-primary-dark">Belum ada dataset yang diunggah</p>
              <p className="text-sm text-secondary">Unggah file Excel di atas untuk memulai.</p>
            </div>
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-border bg-surface/60">
                    {['Nama File', 'Sheet', 'Baris', 'Kolom', 'Ukuran', 'Tanggal Upload', 'Pengunggah', 'Status', 'Aksi'].map((h) => (
                      <th key={h} className="px-4 py-3 text-left text-xs font-semibold text-secondary uppercase tracking-wide whitespace-nowrap">
                        {h}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {history.map((ds, i) => {
                    let sheetName = '—'
                    try { sheetName = JSON.parse(ds.notes?.split('|')[0] || '{}').sheet_name || '—' } catch {}
                    const hasAnalysis = (ds.analysis_count || 0) > 0
                    return (
                      <tr key={ds.id} className={clsx('border-b border-border/60 hover:bg-surface/40 transition-colors', i % 2 === 1 && 'bg-surface/20')}>
                        <td className="px-4 py-3 font-medium text-primary-dark max-w-[200px]">
                          <span className="flex items-center gap-2">
                            <FileSpreadsheet className="h-4 w-4 text-secondary flex-shrink-0" />
                            <span className="truncate" title={ds.filename_original}>{ds.filename_original}</span>
                          </span>
                        </td>
                        <td className="px-4 py-3 text-secondary whitespace-nowrap">{sheetName}</td>
                        <td className="px-4 py-3 text-primary-dark">{ds.row_count ?? '—'}</td>
                        <td className="px-4 py-3 text-primary-dark">{ds.column_count ?? '—'}</td>
                        <td className="px-4 py-3 text-secondary whitespace-nowrap">{fmtBytes(ds.file_size_bytes)}</td>
                        <td className="px-4 py-3 text-secondary whitespace-nowrap">{fmtDate(ds.uploaded_at)}</td>
                        <td className="px-4 py-3 text-secondary">{ds.uploader_username || '—'}</td>
                        <td className="px-4 py-3">
                          <span className={clsx(
                            'inline-flex items-center gap-1 text-xs px-2.5 py-1 rounded-full border font-medium',
                            hasAnalysis ? 'text-green-700 bg-green-50 border-green-200' : 'text-yellow-700 bg-yellow-50 border-yellow-200'
                          )}>
                            {hasAnalysis ? <CheckCircle className="h-3 w-3" /> : <AlertTriangle className="h-3 w-3" />}
                            {hasAnalysis ? 'Ada Analisis' : 'Belum Diproses'}
                          </span>
                        </td>
                        <td className="px-4 py-3">
                          <div className="flex items-center gap-1">
                            <button
                              onClick={() => handleOpenPreview(ds.id)}
                              title="Preview dataset"
                              className="p-2 rounded-lg text-secondary hover:bg-surface hover:text-primary-dark transition-colors"
                            >
                              <Eye className="h-4 w-4" />
                            </button>
                            <button
                              onClick={() => navigate(`/preprocessing?dataset_id=${ds.id}`)}
                              title="Lanjut ke Preprocessing"
                              className="p-2 rounded-lg text-primary hover:bg-primary/10 transition-colors"
                            >
                              <ArrowRight className="h-4 w-4" />
                            </button>
                            <button
                              onClick={() => setDeleteTarget(ds)}
                              title="Hapus dataset"
                              className="p-2 rounded-lg text-red-600 hover:bg-red-50 transition-colors"
                            >
                              <Trash2 className="h-4 w-4" />
                            </button>
                          </div>
                        </td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
      </div>

      {/* Preview Modal */}
      <Modal
        open={previewOpen}
        onClose={() => setPreviewOpen(false)}
        title={previewData ? `Preview: ${previewData.filename}` : 'Preview Dataset'}
        maxWidth="max-w-[95vw]"
      >
        <div>
          {previewLoading ? (
            <div className="flex justify-center py-16">
              <Loader2 className="h-8 w-8 animate-spin text-secondary" />
            </div>
          ) : previewData ? (
            <div className="space-y-3">
              <div className="flex flex-wrap gap-4 text-xs text-secondary">
                <span>Sheet: <strong className="text-primary-dark">{previewData.sheet_name}</strong></span>
                <span>{previewData.row_count} baris</span>
                <span>{previewData.columns?.length} kolom</span>
              </div>
              <PreviewTable columns={previewData.columns} rows={previewData.rows} />
            </div>
          ) : null}
        </div>
      </Modal>

      {/* Delete Confirmation Modal */}
      <Modal
        open={!!deleteTarget}
        onClose={() => { if (!deleting) setDeleteTarget(null) }}
        title="Hapus Dataset"
      >
        {deleteTarget && (
          <div className="space-y-4">
            <p className="text-sm text-primary-dark">
              Apakah Anda yakin ingin menghapus dataset{' '}
              <strong>{deleteTarget.filename_original}</strong>?
            </p>
            {(deleteTarget.analysis_count || 0) > 0 && (
              <div className="flex items-start gap-2 rounded-lg border border-yellow-200 bg-yellow-50 p-3 text-xs text-yellow-800">
                <AlertTriangle className="h-4 w-4 flex-shrink-0 mt-0.5" />
                <span>
                  Dataset ini memiliki <strong>{deleteTarget.analysis_count}</strong> riwayat analisis.
                  Dataset tidak dapat dihapus selama masih digunakan oleh analisis.
                </span>
              </div>
            )}
            <div className="flex items-center justify-end gap-2 pt-2 border-t border-border">
              <Button
                variant="outline"
                size="sm"
                onClick={() => setDeleteTarget(null)}
                disabled={deleting}
              >
                Batal
              </Button>
              <Button
                variant="danger"
                size="sm"
                loading={deleting}
                disabled={(deleteTarget.analysis_count || 0) > 0}
                onClick={handleDeleteDataset}
              >
                <Trash2 className="h-4 w-4" />
                Hapus
              </Button>
            </div>
          </div>
        )}
      </Modal>
    </>
  )
}
