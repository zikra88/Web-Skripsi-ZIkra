/**
 * Preprocessing Data Guru Page (Admin-only).
 * Implements 7-step interactive preprocessing pipeline:
 *   1. Validasi Data
 *   2. Pembersihan Data
 *   3. Normalisasi Jabatan
 *   4. Perhitungan Jam Ekuivalensi
 *   5. Identifikasi Outlier (IQR)
 *   6. Transformasi Square Root
 *   7. Standardisasi Z-Score + Dataset Final & Export
 */
import React, { useState, useEffect, useCallback } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { clsx } from 'clsx'
import {
  FileSpreadsheet, Play, RefreshCw, CheckCircle, AlertTriangle,
  AlertCircle, Clock, Loader2, ChevronLeft, ChevronRight,
  Download, Plus, Trash2, Database, Layers, ArrowRight,
  BarChart2, Sparkles, ShieldAlert, Table as TableIcon,
  ExternalLink, FolderOpen,
} from 'lucide-react'
import {
  ResponsiveContainer, BarChart, Bar, XAxis, YAxis, CartesianGrid,
  Tooltip, Legend, ScatterChart, Scatter, ZAxis, ReferenceLine,
} from 'recharts'
import preprocessingService from '../services/preprocessingService'
import { roleRefService } from '../services/roleRefService'
import {
  Button, Card, CardHeader, CardContent, Badge, Alert,
  Spinner, Input, Table, Th, Td, Modal,
} from '../components/ui'

// ─── Step Definitions ─────────────────────────────────────────────────────────

const STEPS = [
  {
    key: 'validate',
    number: 1,
    title: 'Validasi Data',
    shortTitle: 'Validasi',
    description: 'Memeriksa kelengkapan kolom wajib, jumlah baris/kolom, tipe data, dan nilai kosong pada dataset mentah.',
  },
  {
    key: 'clean',
    number: 2,
    title: 'Pembersihan Data',
    shortTitle: 'Pembersihan',
    description: 'Menghapus baris duplikat identik, memvalidasi nilai Jam Mengajar, dan meninjau kolom identitas atau jabatan kosong.',
  },
  {
    key: 'normalize',
    number: 3,
    title: 'Normalisasi Jabatan',
    shortTitle: 'Normalisasi',
    description: 'Mencocokkan otomatis nama jabatan tambahan dengan Data Konversi Jabatan Tambahan yang tersedia serta kamus alias; hanya menandai peninjauan jika nama jabatan tidak ditemukan.',
  },
  {
    key: 'equivalence',
    number: 4,
    title: 'Perhitungan Jam Ekuivalensi',
    shortTitle: 'Ekuivalensi',
    description: 'Menghitung total Jam Ekuivalen Tugas Tambahan berdasarkan tabel referensi jabatan aktif.',
  },
  {
    key: 'outlier',
    number: 5,
    title: 'Identifikasi Outlier (IQR)',
    shortTitle: 'Outlier IQR',
    description: 'Mendeteksi nilai ekstrem menggunakan metode Interquartile Range (Q1 - 1.5*IQR hingga Q3 + 1.5*IQR) tanpa menghapus data.',
  },
  {
    key: 'transform',
    number: 6,
    title: 'Transformasi Square Root',
    shortTitle: 'Transformasi',
    description: 'Menerapkan transformasi akar kuadrat (sqrt) untuk mengurangi kemencengan (skewness) distribusi data.',
  },
  {
    key: 'standardize',
    number: 7,
    title: 'Standardisasi Z-Score',
    shortTitle: 'Z-Score',
    description: 'Menstandarisasi variabel hasil transformasi ke skala Z-Score (mean = 0, std = 1) menggunakan StandardScaler.',
  },
]

const STATUS_META = {
  pending:      { label: 'Belum dimulai',  variant: 'default', icon: Clock },
  running:      { label: 'Sedang diproses', variant: 'info',    icon: Loader2 },
  completed:    { label: 'Selesai',        variant: 'success', icon: CheckCircle },
  needs_review: { label: 'Perlu ditinjau', variant: 'warning', icon: AlertTriangle },
  failed:       { label: 'Gagal',          variant: 'danger',  icon: AlertCircle },
}

function StatusBadge({ status }) {
  const meta = STATUS_META[status] || STATUS_META.pending
  const Icon = meta.icon
  return (
    <Badge variant={meta.variant} className="gap-1.5">
      <Icon className={clsx('h-3.5 w-3.5', status === 'running' && 'animate-spin')} />
      {meta.label}
    </Badge>
  )
}

function formatNum(v, decimals = 2) {
  if (v === null || v === undefined || Number.isNaN(Number(v))) return '-'
  return Number(v).toFixed(decimals)
}

function formatDate(iso) {
  if (!iso) return '-'
  try {
    return new Date(iso).toLocaleString('id-ID', {
      day: '2-digit', month: 'short', year: 'numeric',
      hour: '2-digit', minute: '2-digit',
    })
  } catch {
    return iso
  }
}

function parseSheetName(notes) {
  if (!notes) return '-'
  try {
    const meta = JSON.parse(notes.split('|')[0])
    return meta.sheet_name || '-'
  } catch {
    return '-'
  }
}

function StatBox({ label, value, sub, highlight }) {
  return (
    <div className={clsx(
      'rounded-xl border p-4 bg-white',
      highlight === 'warning' ? 'border-yellow-300 bg-yellow-50/40' :
      highlight === 'danger' ? 'border-red-300 bg-red-50/40' :
      highlight === 'success' ? 'border-green-300 bg-green-50/40' :
      highlight === 'info' ? 'border-blue-300 bg-blue-50/40' :
      'border-border'
    )}>
      <p className="text-xs font-medium text-secondary uppercase tracking-wide">{label}</p>
      <p className="text-2xl font-bold text-primary-dark mt-1">{value}</p>
      {sub && <p className="text-xs text-secondary mt-1">{sub}</p>}
    </div>
  )
}

// ─── Reusable Step Preview Table ──────────────────────────────────────────────

function StepPreviewTable({ preview, loading, highlightCols = [] }) {
  const [page, setPage] = useState(1)
  const pageSize = 15

  useEffect(() => {
    setPage(1)
  }, [preview])

  if (loading) {
    return (
      <div className="flex items-center justify-center py-8 gap-2 text-sm text-secondary">
        <Spinner size="sm" /> Memuat preview data...
      </div>
    )
  }

  if (!preview || !preview.rows || preview.rows.length === 0) {
    return (
      <p className="text-sm text-secondary italic py-4 text-center">
        Belum ada data preview untuk tahapan ini.
      </p>
    )
  }

  const totalPages = Math.max(1, Math.ceil(preview.rows.length / pageSize))
  const start = (page - 1) * pageSize
  const slice = preview.rows.slice(start, start + pageSize)

  return (
    <div className="space-y-3">
      <div className="flex items-center justify-between text-xs text-secondary">
        <span>
          Menampilkan {start + 1}–{Math.min(start + pageSize, preview.rows.length)} dari {preview.rows.length} baris preview
          {preview.total_rows > preview.rows.length && ` (total dataset tahap ini: ${preview.total_rows} baris)`}
        </span>
        {totalPages > 1 && (
          <div className="flex items-center gap-1.5">
            <Button
              size="sm"
              variant="outline"
              disabled={page <= 1}
              onClick={() => setPage((p) => p - 1)}
            >
              <ChevronLeft className="h-3.5 w-3.5" />
            </Button>
            <span className="px-2 font-medium text-primary-dark">
              Hal {page} / {totalPages}
            </span>
            <Button
              size="sm"
              variant="outline"
              disabled={page >= totalPages}
              onClick={() => setPage((p) => p + 1)}
            >
              <ChevronRight className="h-3.5 w-3.5" />
            </Button>
          </div>
        )}
      </div>

      <Table>
        <thead>
          <tr>
            <Th className="w-12">#</Th>
            {preview.columns.map((col) => (
              <Th
                key={col}
                className={clsx(
                  'whitespace-nowrap',
                  highlightCols.includes(col) && 'bg-primary/10 text-primary-dark'
                )}
              >
                {col}
              </Th>
            ))}
          </tr>
        </thead>
        <tbody>
          {slice.map((row, idx) => (
            <tr key={start + idx} className="hover:bg-surface/60">
              <Td className="text-xs text-secondary">{start + idx + 1}</Td>
              {preview.columns.map((col) => {
                const val = row[col]
                const display = val === null || val === undefined || val === ''
                  ? <span className="text-border italic">kosong</span>
                  : typeof val === 'boolean'
                    ? (val ? 'Ya' : 'Tidak')
                    : typeof val === 'number' && !Number.isInteger(val)
                      ? val.toFixed(4)
                      : String(val)
                return (
                  <Td
                    key={col}
                    className={clsx(
                      'max-w-[220px] truncate text-xs',
                      highlightCols.includes(col) && 'bg-primary/5 font-medium'
                    )}
                    title={val !== null && val !== undefined ? String(val) : ''}
                  >
                    {display}
                  </Td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </Table>
    </div>
  )
}

// ─── Dataset & Analysis Selector Screen ───────────────────────────────────────

function DatasetAnalysisPicker({
  datasets,
  analyses,
  loading,
  onStartAnalysis,
  onSelectExisting,
  onDeleteAnalysis,
}) {
  const [selectedDatasetId, setSelectedDatasetId] = useState(null)
  const [analysisName, setAnalysisName] = useState('')
  const [description, setDescription] = useState('')
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState('')

  const selectedDataset = datasets.find((d) => d.id === selectedDatasetId)

  useEffect(() => {
    if (selectedDataset && !analysisName) {
      const base = selectedDataset.filename_original.replace(/\.(xlsx|xls)$/i, '')
      setAnalysisName(`Analisis ${base}`)
    }
  }, [selectedDataset]) // eslint-disable-line react-hooks/exhaustive-deps

  const handleStart = async (e) => {
    e.preventDefault()
    if (!selectedDatasetId) {
      setError('Silakan pilih dataset terlebih dahulu.')
      return
    }
    if (!analysisName.trim()) {
      setError('Nama analisis wajib diisi.')
      return
    }
    setError('')
    setCreating(true)
    try {
      await onStartAnalysis(selectedDatasetId, analysisName.trim(), description.trim() || null)
    } catch (err) {
      setError(err?.response?.data?.detail || 'Gagal membuat analisis baru.')
    } finally {
      setCreating(false)
    }
  }

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Left: Dataset Selection */}
        <div className="lg:col-span-2 space-y-4">
          <Card>
            <CardHeader>
              <div className="flex items-center gap-2">
                <Database className="h-5 w-5 text-primary" />
                <h2 className="text-base font-semibold text-primary-dark">
                  1. Pilih Dataset Sumber
                </h2>
              </div>
              <Badge>{datasets.length} dataset tersedia</Badge>
            </CardHeader>
            <CardContent>
              {loading ? (
                <div className="flex justify-center py-10"><Spinner /></div>
              ) : datasets.length === 0 ? (
                <Alert type="warning" title="Belum ada dataset">
                  Belum ada file Excel yang diunggah. Silakan unggah dataset guru terlebih dahulu di halaman{' '}
                  <Link to="/upload" className="underline font-semibold">Upload Data Guru</Link>.
                </Alert>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {datasets.map((ds) => {
                    const isSelected = ds.id === selectedDatasetId
                    return (
                      <button
                        key={ds.id}
                        type="button"
                        onClick={() => {
                          setSelectedDatasetId(ds.id)
                          const base = ds.filename_original.replace(/\.(xlsx|xls)$/i, '')
                          setAnalysisName(`Analisis ${base}`)
                        }}
                        className={clsx(
                          'text-left rounded-xl border p-4 transition-all',
                          isSelected
                            ? 'border-primary bg-primary/5 ring-2 ring-primary/20'
                            : 'border-border bg-white hover:border-secondary hover:bg-surface'
                        )}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <div className="flex items-center gap-2.5 min-w-0">
                            <div className={clsx(
                              'h-9 w-9 rounded-lg flex items-center justify-center flex-shrink-0',
                              isSelected ? 'bg-primary text-white' : 'bg-surface text-primary'
                            )}>
                              <FileSpreadsheet className="h-5 w-5" />
                            </div>
                            <div className="min-w-0">
                              <p className="text-sm font-semibold text-primary-dark truncate" title={ds.filename_original}>
                                {ds.filename_original}
                              </p>
                              <p className="text-xs text-secondary">
                                Sheet: {parseSheetName(ds.notes)}
                              </p>
                            </div>
                          </div>
                          {isSelected && (
                            <CheckCircle className="h-5 w-5 text-primary flex-shrink-0" />
                          )}
                        </div>
                        <div className="mt-3 pt-3 border-t border-border/60 grid grid-cols-2 gap-2 text-xs text-secondary">
                          <span>Baris: <strong className="text-primary-dark">{ds.row_count ?? '-'}</strong></span>
                          <span>Kolom: <strong className="text-primary-dark">{ds.column_count ?? '-'}</strong></span>
                          <span className="col-span-2 truncate">
                            Diunggah: {formatDate(ds.uploaded_at)} ({ds.uploader_username || 'admin'})
                          </span>
                        </div>
                      </button>
                    )
                  })}
                </div>
              )}
            </CardContent>
          </Card>

          {/* Existing Analyses History */}
          {analyses.length > 0 && (
            <Card>
              <CardHeader>
                <div className="flex items-center gap-2">
                  <FolderOpen className="h-5 w-5 text-primary" />
                  <h2 className="text-base font-semibold text-primary-dark">
                    Riwayat Analisis Preprocessing
                  </h2>
                </div>
                <span className="text-xs text-secondary">{analyses.length} analisis</span>
              </CardHeader>
              <CardContent className="p-0">
                <Table className="border-0 rounded-none">
                  <thead>
                    <tr>
                      <Th>Nama Analisis</Th>
                      <Th>Dataset ID</Th>
                      <Th>Status</Th>
                      <Th>Dibuat</Th>
                      <Th className="text-right">Aksi</Th>
                    </tr>
                  </thead>
                  <tbody>
                    {analyses.map((a) => {
                      const ds = datasets.find((d) => d.id === a.dataset_id)
                      return (
                        <tr key={a.id} className="hover:bg-surface/60">
                          <Td className="font-medium">{a.name}</Td>
                          <Td className="text-xs text-secondary">
                            {ds ? ds.filename_original : `#${a.dataset_id}`}
                          </Td>
                          <Td><StatusBadge status={a.status} /></Td>
                          <Td className="text-xs text-secondary">{formatDate(a.created_at)}</Td>
                          <Td className="text-right">
                            <div className="inline-flex items-center justify-end gap-1.5">
                              <Button
                                size="sm"
                                variant="outline"
                                onClick={() => onSelectExisting(a.id)}
                              >
                                Buka <ArrowRight className="h-3.5 w-3.5" />
                              </Button>
                              <button
                                onClick={() => onDeleteAnalysis(a)}
                                title="Hapus analisis preprocessing"
                                className="p-1.5 rounded-lg text-red-400 hover:bg-red-50 hover:text-red-600 transition-colors"
                              >
                                <Trash2 className="h-4 w-4" />
                              </button>
                            </div>
                          </Td>
                        </tr>
                      )
                    })}
                  </tbody>
                </Table>
              </CardContent>
            </Card>
          )}
        </div>

        {/* Right: Create Analysis Form */}
        <div>
          <Card className="sticky top-6">
            <CardHeader>
              <div className="flex items-center gap-2">
                <Sparkles className="h-5 w-5 text-primary" />
                <h2 className="text-base font-semibold text-primary-dark">
                  2. Buat Analisis Baru
                </h2>
              </div>
            </CardHeader>
            <CardContent>
              <form onSubmit={handleStart} className="space-y-4">
                {error && <Alert type="error">{error}</Alert>}

                {selectedDataset ? (
                  <div className="rounded-lg bg-surface border border-border p-3 text-xs space-y-1">
                    <p className="font-semibold text-primary-dark">Dataset Terpilih:</p>
                    <p className="text-primary">{selectedDataset.filename_original}</p>
                    <p className="text-secondary">
                      {selectedDataset.row_count} baris • {selectedDataset.column_count} kolom • Sheet: {parseSheetName(selectedDataset.notes)}
                    </p>
                  </div>
                ) : (
                  <div className="rounded-lg border border-dashed border-border p-3 text-xs text-secondary text-center">
                    Pilih salah satu dataset di sebelah kiri.
                  </div>
                )}

                <Input
                  label="Nama Analisis"
                  placeholder="Contoh: Analisis Beban Kerja Guru 2026"
                  value={analysisName}
                  onChange={(e) => setAnalysisName(e.target.value)}
                  required
                />

                <div className="flex flex-col gap-1">
                  <label className="text-sm font-medium text-primary-dark">
                    Catatan / Deskripsi <span className="text-xs text-secondary font-normal">(opsional)</span>
                  </label>
                  <textarea
                    rows={3}
                    value={description}
                    onChange={(e) => setDescription(e.target.value)}
                    placeholder="Keterangan singkat tujuan analisis..."
                    className="w-full rounded-lg border border-border bg-white px-3 py-2 text-sm text-primary-dark placeholder:text-border focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary"
                  />
                </div>

                <Button
                  type="submit"
                  className="w-full"
                  loading={creating}
                  disabled={!selectedDatasetId || creating}
                >
                  <Play className="h-4 w-4" />
                  Mulai Preprocessing
                </Button>
              </form>
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  )
}

// ─── Main Page ────────────────────────────────────────────────────────────────

export default function PreprocessingPage() {
  const navigate = useNavigate()
  const [datasets, setDatasets] = useState([])
  const [analyses, setAnalyses] = useState([])
  const [loadingInit, setLoadingInit] = useState(true)

  const [currentAnalysis, setCurrentAnalysis] = useState(null)
  const [stepsMap, setStepsMap] = useState({})
  const [activeTab, setActiveTab] = useState('validate')
  const [runningStep, setRunningStep] = useState(null)
  const [stepError, setStepError] = useState('')
  const [stepSuccess, setStepSuccess] = useState('')

  // Step preview data
  const [previewData, setPreviewData] = useState(null)
  const [loadingPreview, setLoadingPreview] = useState(false)

  // Clean step state
  const [confirmEmptyJabatan, setConfirmEmptyJabatan] = useState(false)

  // Normalize step alias states
  const [aliases, setAliases] = useState([])
  const [roleRefs, setRoleRefs] = useState([])
  const [aliasInputs, setAliasInputs] = useState({})
  const [savingAlias, setSavingAlias] = useState(null)

  // Final data state
  const [finalData, setFinalData] = useState(null)
  const [loadingFinal, setLoadingFinal] = useState(false)
  const [downloading, setDownloading] = useState('')
  const [eqDetailRow, setEqDetailRow] = useState(null)
  const [deleteAnalysisTarget, setDeleteAnalysisTarget] = useState(null)
  const [deletingAnalysis, setDeletingAnalysis] = useState(false)

  const handleConfirmDeleteAnalysis = async () => {
    if (!deleteAnalysisTarget) return
    setDeletingAnalysis(true)
    try {
      await preprocessingService.deleteAnalysis(deleteAnalysisTarget.id)
      setDeleteAnalysisTarget(null)
      loadInitial()
    } catch (err) {
      setStepError(err?.response?.data?.detail || 'Gagal menghapus analisis preprocessing.')
    } finally {
      setDeletingAnalysis(false)
    }
  }

  const loadInitial = useCallback(async () => {
    setLoadingInit(true)
    try {
      const [dsList, anList] = await Promise.all([
        preprocessingService.listDatasets(),
        preprocessingService.listAnalyses(),
      ])
      setDatasets(dsList)
      setAnalyses(anList)
    } catch (err) {
      console.error('Failed to load datasets/analyses:', err)
    } finally {
      setLoadingInit(false)
    }
  }, [])

  useEffect(() => {
    loadInitial()
  }, [loadInitial])

  const loadAnalysisDetail = useCallback(async (analysisId) => {
    try {
      const data = await preprocessingService.getAnalysis(analysisId)
      setCurrentAnalysis(data.analysis)
      const map = {}
      for (const s of data.steps) {
        map[s.step] = s
      }
      setStepsMap(map)
      if (map.clean?.summary?.jabatan_confirmed) {
        setConfirmEmptyJabatan(true)
      }
      return map
    } catch (err) {
      setStepError(err?.response?.data?.detail || 'Gagal memuat detail analisis.')
      return {}
    }
  }, [])

  const loadPreview = useCallback(async (analysisId, stepKey) => {
    setLoadingPreview(true)
    setPreviewData(null)
    try {
      const data = await preprocessingService.getStepData(analysisId, stepKey, 200)
      setPreviewData(data)
    } catch {
      setPreviewData(null)
    } finally {
      setLoadingPreview(false)
    }
  }, [])

  const loadAliasesAndRefs = useCallback(async () => {
    try {
      const [aliasList, refRes] = await Promise.all([
        preprocessingService.listAliases(),
        roleRefService.list(false),
      ])
      setAliases(aliasList)
      setRoleRefs(refRes.data || [])
    } catch {
      // non-fatal
    }
  }, [])

  const loadFinalData = useCallback(async (analysisId) => {
    setLoadingFinal(true)
    try {
      const data = await preprocessingService.getFinalData(analysisId)
      setFinalData(data)
    } catch {
      setFinalData(null)
    } finally {
      setLoadingFinal(false)
    }
  }, [])

  // Whenever currentAnalysis or activeTab changes, fetch preview & extras if step has run
  useEffect(() => {
    if (!currentAnalysis) return
    setStepError('')
    setStepSuccess('')
    const stepRec = stepsMap[activeTab]
    if (stepRec && stepRec.status !== 'pending' && stepRec.status !== 'failed') {
      loadPreview(currentAnalysis.id, activeTab)
    } else {
      setPreviewData(null)
    }

    if (activeTab === 'normalize') {
      loadAliasesAndRefs()
    }
    if (activeTab === 'standardize' && stepRec?.status === 'completed') {
      loadFinalData(currentAnalysis.id)
    } else if (activeTab !== 'standardize') {
      setFinalData(null)
    }
  }, [currentAnalysis, activeTab, stepsMap, loadPreview, loadAliasesAndRefs, loadFinalData])

  const handleStartAnalysis = async (datasetId, name, description) => {
    const created = await preprocessingService.createAnalysis(datasetId, name, description)
    setAnalyses((prev) => [created, ...prev])
    setStepsMap({})
    setCurrentAnalysis(created)
    setActiveTab('validate')
    setConfirmEmptyJabatan(false)
    setFinalData(null)
  }

  const handleSelectExisting = async (analysisId) => {
    const map = await loadAnalysisDetail(analysisId)
    // Jump to first non-completed step or validate
    const firstPending = STEPS.find((s) => !map[s.key] || map[s.key].status === 'pending')
    setActiveTab(firstPending ? firstPending.key : 'standardize')
  }

  const handleRunStep = async (stepKey, overrideConfirmEmpty) => {
    if (!currentAnalysis) return
    setRunningStep(stepKey)
    setStepError('')
    setStepSuccess('')
    try {
      if (stepKey === 'validate') {
        await preprocessingService.runValidate(currentAnalysis.id)
      } else if (stepKey === 'clean') {
        const flag = overrideConfirmEmpty !== undefined ? overrideConfirmEmpty : confirmEmptyJabatan
        await preprocessingService.runClean(currentAnalysis.id, flag)
      } else if (stepKey === 'normalize') {
        await preprocessingService.runNormalize(currentAnalysis.id)
      } else if (stepKey === 'equivalence') {
        await preprocessingService.runEquivalence(currentAnalysis.id)
      } else if (stepKey === 'outlier') {
        await preprocessingService.runOutlier(currentAnalysis.id)
      } else if (stepKey === 'transform') {
        await preprocessingService.runTransform(currentAnalysis.id)
      } else if (stepKey === 'standardize') {
        await preprocessingService.runStandardize(currentAnalysis.id)
      }

      const updatedMap = await loadAnalysisDetail(currentAnalysis.id)
      const st = updatedMap[stepKey]?.status
      if (st === 'needs_review') {
        setStepSuccess('Tahap selesai dengan catatan yang perlu ditinjau.')
      } else {
        setStepSuccess(`Tahap ${STEPS.find((s) => s.key === stepKey)?.title} berhasil dijalankan.`)
      }
    } catch (err) {
      setStepError(err?.response?.data?.detail || 'Terjadi kesalahan saat memproses tahapan.')
      await loadAnalysisDetail(currentAnalysis.id)
    } finally {
      setRunningStep(null)
    }
  }

  const handleSaveAlias = async (rawToken) => {
    const canonical = (aliasInputs[rawToken] || '').trim()
    if (!canonical) {
      setStepError(`Masukkan nama jabatan kanonik untuk "${rawToken}".`)
      return
    }
    setSavingAlias(rawToken)
    setStepError('')
    try {
      await preprocessingService.createAlias(rawToken, canonical)
      await loadAliasesAndRefs()
      setStepSuccess(`Alias "${rawToken}" → "${canonical}" disimpan. Klik "Jalankan Ulang Normalisasi" untuk memperbarui hasil.`)
    } catch (err) {
      setStepError(err?.response?.data?.detail || 'Gagal menyimpan alias.')
    } finally {
      setSavingAlias(null)
    }
  }

  const handleDeleteAlias = async (aliasId) => {
    try {
      await preprocessingService.deleteAlias(aliasId)
      await loadAliasesAndRefs()
    } catch (err) {
      setStepError(err?.response?.data?.detail || 'Gagal menonaktifkan alias.')
    }
  }

  const handleDownload = async (type) => {
    if (!currentAnalysis) return
    setDownloading(type)
    try {
      if (type === 'excel') {
        await preprocessingService.downloadFile(
          preprocessingService.exportExcelUrl(currentAnalysis.id),
          `preprocessing_analisis_${currentAnalysis.id}.xlsx`
        )
      } else {
        await preprocessingService.downloadFile(
          preprocessingService.exportCsvUrl(currentAnalysis.id),
          `dataset_final_analisis_${currentAnalysis.id}.csv`
        )
      }
    } catch (err) {
      setStepError(err?.response?.data?.detail || 'Gagal mengunduh file.')
    } finally {
      setDownloading('')
    }
  }

  // ── Render ────────────────────────────────────────────────────────────────

  const activeStepDef = STEPS.find((s) => s.key === activeTab) || STEPS[0]
  const activeStepIdx = STEPS.findIndex((s) => s.key === activeTab)
  const activeStepRec = stepsMap[activeTab]
  const activeStatus = activeStepRec?.status || 'pending'
  const summary = activeStepRec?.summary || null

  const linkedDataset = currentAnalysis
    ? datasets.find((d) => d.id === currentAnalysis.dataset_id)
    : null

  return (
    <div className="space-y-6">
      {/* Page Title */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-primary-dark">Preprocessing Data Guru</h1>
          <p className="text-sm text-secondary mt-1">
            Tahapan persiapan data bertahap mulai dari validasi hingga standardisasi Z-Score sebelum K-Means Clustering.
          </p>
        </div>
        {currentAnalysis && (
          <Button
            variant="outline"
            onClick={() => {
              setCurrentAnalysis(null)
              setStepsMap({})
              setPreviewData(null)
              setFinalData(null)
              loadInitial()
            }}
          >
            <Layers className="h-4 w-4" /> Ganti / Buat Analisis
          </Button>
        )}
      </div>

      {/* Mode 1: Dataset & Analysis Picker */}
      {!currentAnalysis ? (
        <DatasetAnalysisPicker
          datasets={datasets}
          analyses={analyses}
          loading={loadingInit}
          onStartAnalysis={handleStartAnalysis}
          onSelectExisting={handleSelectExisting}
          onDeleteAnalysis={(a) => setDeleteAnalysisTarget(a)}
        />
      ) : (
        <div className="space-y-6">
          {/* Analysis Header */}
          <Card>
            <CardContent className="py-4 px-6">
              <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-4">
                <div className="space-y-1">
                  <div className="flex items-center gap-3 flex-wrap">
                    <h2 className="text-lg font-bold text-primary-dark">{currentAnalysis.name}</h2>
                    <StatusBadge status={currentAnalysis.status} />
                  </div>
                  <p className="text-xs text-secondary flex flex-wrap gap-x-4 gap-y-1">
                    <span>Dataset: <strong className="text-primary-dark">{linkedDataset?.filename_original || `#${currentAnalysis.dataset_id}`}</strong></span>
                    {linkedDataset && (
                      <>
                        <span>Sheet: <strong className="text-primary-dark">{parseSheetName(linkedDataset.notes)}</strong></span>
                        <span>Baris Awal: <strong className="text-primary-dark">{linkedDataset.row_count}</strong></span>
                      </>
                    )}
                    <span>Dibuat: {formatDate(currentAnalysis.created_at)}</span>
                  </p>
                </div>

                {/* Progress summary pills */}
                <div className="flex items-center gap-2 text-xs">
                  <span className="text-secondary">Progres:</span>
                  <span className="font-bold text-primary-dark">
                    {STEPS.filter((s) => stepsMap[s.key]?.status === 'completed').length} / {STEPS.length} Selesai
                  </span>
                </div>
              </div>
            </CardContent>
          </Card>

          {/* Horizontal 7-Step Navigation */}
          <div className="overflow-x-auto pb-1">
            <div className="grid grid-cols-7 min-w-[820px] gap-2">
              {STEPS.map((step) => {
                const st = stepsMap[step.key]?.status || 'pending'
                const isActive = activeTab === step.key
                const meta = STATUS_META[st] || STATUS_META.pending
                const Icon = meta.icon
                return (
                  <button
                    key={step.key}
                    type="button"
                    onClick={() => setActiveTab(step.key)}
                    className={clsx(
                      'flex flex-col items-start gap-1.5 rounded-xl border p-3 text-left transition-all',
                      isActive
                        ? 'border-primary bg-primary text-white shadow-card-md'
                        : st === 'completed'
                          ? 'border-green-200 bg-green-50/60 text-primary-dark hover:border-primary'
                          : st === 'needs_review'
                            ? 'border-yellow-300 bg-yellow-50/70 text-primary-dark hover:border-primary'
                            : st === 'failed'
                              ? 'border-red-200 bg-red-50/60 text-primary-dark hover:border-primary'
                              : 'border-border bg-white text-primary-dark hover:border-secondary'
                    )}
                  >
                    <div className="flex items-center justify-between w-full">
                      <span className={clsx(
                        'text-[11px] font-bold px-2 py-0.5 rounded-full',
                        isActive ? 'bg-white/20 text-white' : 'bg-surface text-primary-dark'
                      )}>
                        Tahap {step.number}
                      </span>
                      <Icon className={clsx(
                        'h-4 w-4',
                        isActive ? 'text-white' :
                        st === 'completed' ? 'text-green-600' :
                        st === 'needs_review' ? 'text-yellow-600' :
                        st === 'failed' ? 'text-red-500' : 'text-secondary',
                        st === 'running' && 'animate-spin'
                      )} />
                    </div>
                    <p className="text-xs font-semibold leading-tight mt-0.5">{step.shortTitle}</p>
                    <span className={clsx(
                      'text-[10px]',
                      isActive ? 'text-white/80' : 'text-secondary'
                    )}>
                      {meta.label}
                    </span>
                  </button>
                )
              })}
            </div>
          </div>

          {/* Alerts */}
          {stepError && (
            <Alert type="error" title="Gagal Memproses" onClose={() => setStepError('')}>
              {stepError}
            </Alert>
          )}
          {stepSuccess && (
            <Alert type="success" onClose={() => setStepSuccess('')}>
              {stepSuccess}
            </Alert>
          )}

          {/* Active Step Card */}
          <Card>
            <CardHeader className="flex-col sm:flex-row sm:items-center gap-4">
              <div className="space-y-1">
                <div className="flex items-center gap-3 flex-wrap">
                  <span className="text-xs font-bold uppercase tracking-wider px-2.5 py-1 rounded-md bg-primary/10 text-primary">
                    Tahap {activeStepDef.number} dari {STEPS.length}
                  </span>
                  <h3 className="text-lg font-bold text-primary-dark">{activeStepDef.title}</h3>
                  <StatusBadge status={activeStatus} />
                </div>
                <p className="text-sm text-secondary">{activeStepDef.description}</p>
              </div>

              <div className="flex items-center gap-2 flex-shrink-0">
                <Button
                  onClick={() => handleRunStep(activeTab)}
                  loading={runningStep === activeTab}
                  disabled={runningStep !== null}
                >
                  {activeStatus === 'pending' ? (
                    <><Play className="h-4 w-4" /> Jalankan Tahap</>
                  ) : (
                    <><RefreshCw className="h-4 w-4" /> Jalankan Ulang</>
                  )}
                </Button>
              </div>
            </CardHeader>

            <CardContent className="space-y-6">
              {/* Row count banner if ran */}
              {activeStepRec && activeStatus !== 'pending' && (
                <div className="flex flex-wrap items-center gap-6 rounded-xl bg-surface border border-border px-4 py-3 text-xs">
                  <div>
                    <span className="text-secondary">Data Masuk: </span>
                    <strong className="text-primary-dark text-sm">{activeStepRec.rows_in ?? '-'} baris</strong>
                  </div>
                  <div>
                    <span className="text-secondary">Data Keluar: </span>
                    <strong className="text-primary-dark text-sm">{activeStepRec.rows_out ?? '-'} baris</strong>
                  </div>
                  {activeStepRec.completed_at && (
                    <div className="ml-auto text-secondary">
                      Selesai: {formatDate(activeStepRec.completed_at)}
                    </div>
                  )}
                </div>
              )}

              {activeStepRec?.error_message && activeStatus === 'failed' && (
                <Alert type="error" title="Pesan Error">{activeStepRec.error_message}</Alert>
              )}

              {/* Empty state when step hasn't run yet */}
              {(!summary && activeStatus === 'pending') && (
                <div className="rounded-xl border border-dashed border-border py-12 px-6 text-center space-y-3 bg-surface/50">
                  <div className="h-12 w-12 rounded-full bg-primary/10 text-primary flex items-center justify-center mx-auto">
                    <Play className="h-6 w-6" />
                  </div>
                  <div>
                    <p className="text-sm font-semibold text-primary-dark">
                      Tahap {activeStepDef.title} belum dijalankan
                    </p>
                    <p className="text-xs text-secondary mt-1 max-w-md mx-auto">
                      Klik tombol <strong>Jalankan Tahap</strong> di kanan atas untuk memproses data dan melihat ringkasan serta tabel hasilnya.
                    </p>
                  </div>
                </div>
              )}

              {/* ── STEP 1: VALIDATE ── */}
              {activeTab === 'validate' && summary && (
                <div className="space-y-6">
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                    <StatBox label="Total Baris" value={summary.total_rows} />
                    <StatBox label="Total Kolom" value={summary.total_cols} />
                    <StatBox
                      label="Kolom Wajib Ditemukan"
                      value={`${summary.required_found?.length || 0} / 4`}
                      highlight={summary.is_valid ? 'success' : 'danger'}
                    />
                    <StatBox
                      label="Total Sel Kosong"
                      value={summary.total_nulls}
                      highlight={summary.total_nulls > 0 ? 'warning' : 'success'}
                    />
                  </div>

                  {summary.required_missing?.length > 0 && (
                    <Alert type="error" title="Kolom Wajib Tidak Ditemukan">
                      Kolom berikut tidak ada pada dataset: <strong>{summary.required_missing.join(', ')}</strong>
                    </Alert>
                  )}

                  <div className="space-y-2">
                    <h4 className="text-sm font-semibold text-primary-dark">Ringkasan Validasi Per Kolom</h4>
                    <Table>
                      <thead>
                        <tr>
                          <Th>Nama Kolom</Th>
                          <Th>Tipe Data</Th>
                          <Th>Terisi (Non-Null)</Th>
                          <Th>Kosong (Null)</Th>
                          <Th>Wajib</Th>
                          <Th>Status</Th>
                        </tr>
                      </thead>
                      <tbody>
                        {(summary.col_info || []).map((c) => (
                          <tr key={c.column}>
                            <Td className="font-medium">{c.column}</Td>
                            <Td className="text-xs text-secondary">{c.dtype}</Td>
                            <Td>{c.non_null}</Td>
                            <Td className={c.null_count > 0 ? 'text-yellow-700 font-semibold' : ''}>{c.null_count}</Td>
                            <Td>{c.is_required ? <Badge variant="admin">Wajib</Badge> : <span className="text-xs text-secondary">Opsional</span>}</Td>
                            <Td>
                              {c.status === 'ok'
                                ? <Badge variant="success">Lengkap</Badge>
                                : <Badge variant="warning">Ada Kosong</Badge>}
                            </Td>
                          </tr>
                        ))}
                      </tbody>
                    </Table>
                  </div>
                </div>
              )}

              {/* ── STEP 2: CLEAN ── */}
              {activeTab === 'clean' && summary && (
                <div className="space-y-6">
                  <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-7 gap-4">
                    <StatBox label="Baris Masuk" value={summary.rows_in} />
                    <StatBox label="Baris Keluar" value={summary.rows_out} highlight="success" />
                    <StatBox label="Duplikat Identik Dihapus" value={summary.n_exact_dup} />
                    <StatBox
                      label="Duplikat Digabungkan"
                      value={summary.n_merged_dup_rows ?? 0}
                      highlight={(summary.n_merged_dup_rows ?? 0) > 0 ? 'info' : undefined}
                    />
                    <StatBox
                      label="Pensiun/Mutasi/MD"
                      value={summary.n_pensiun_mutasi_md ?? 0}
                      highlight={(summary.n_pensiun_mutasi_md ?? 0) > 0 ? 'warning' : undefined}
                    />
                    <StatBox
                      label="Jam Mengajar Invalid"
                      value={summary.n_invalid_jam}
                      highlight={summary.n_invalid_jam > 0 ? 'warning' : undefined}
                    />
                    <StatBox
                      label="Jabatan Kosong"
                      value={summary.n_empty_jabatan}
                      highlight={summary.n_empty_jabatan > 0 && !summary.jabatan_confirmed ? 'warning' : undefined}
                    />
                  </div>

                  {(summary.n_cleaned_jam_format > 0 || summary.n_cleaned_jabatan_jam > 0) && (
                    <Alert type="info" title='Pembersihan Format Satuan "Jam"'>
                      <p>
                        Format angka dengan satuan <code>"jam"</code> (misal <code>"24 jam"</code> → <code>24</code>) telah dibersihkan secara otomatis:
                        {summary.n_cleaned_jam_format > 0 && (
                          <span> <strong>{summary.n_cleaned_jam_format}</strong> baris pada Jam Mengajar</span>
                        )}
                        {summary.n_cleaned_jam_format > 0 && summary.n_cleaned_jabatan_jam > 0 && ','}
                        {summary.n_cleaned_jabatan_jam > 0 && (
                          <span> <strong>{summary.n_cleaned_jabatan_jam}</strong> baris pada Jabatan Tambahan</span>
                        )}.
                      </p>
                    </Alert>
                  )}

                  {summary.n_empty_jabatan > 0 && (
                    <Alert
                      type={summary.jabatan_confirmed ? 'info' : 'warning'}
                      title={
                        summary.jabatan_confirmed
                          ? 'Jabatan Tambahan Kosong Telah Dikonfirmasi'
                          : 'Ditemukan Jabatan Tambahan Kosong'
                      }
                    >
                      <div className="space-y-3">
                        <p>
                          Terdapat <strong>{summary.n_empty_jabatan}</strong> baris dengan kolom Jabatan Tambahan kosong.
                          Baris ini dapat diisi otomatis dengan label <code>"Tidak Ada Jabatan Tambahan"</code> (0 jam ekuivalen).
                        </p>
                        <label className="flex items-center gap-2 cursor-pointer font-medium">
                          <input
                            type="checkbox"
                            checked={confirmEmptyJabatan}
                            onChange={(e) => setConfirmEmptyJabatan(e.target.checked)}
                            className="h-4 w-4 rounded border-border text-primary focus:ring-primary"
                          />
                          <span>Konfirmasi isi jabatan kosong dengan &quot;Tidak Ada Jabatan Tambahan&quot;</span>
                        </label>
                        {confirmEmptyJabatan && !summary.jabatan_confirmed && (
                          <Button
                            size="sm"
                            onClick={() => handleRunStep('clean', true)}
                            loading={runningStep === 'clean'}
                          >
                            Terapkan Konfirmasi &amp; Jalankan Ulang Pembersihan
                          </Button>
                        )}
                      </div>
                    </Alert>
                  )}

                  {summary.n_missing_identity > 0 && (
                    <Alert type="warning" title="Identitas Tidak Lengkap">
                      Terdapat {summary.n_missing_identity} baris dengan Nama Guru atau Nama Sekolah kosong.
                    </Alert>
                  )}

                  {summary.merged_duplicates?.length > 0 && (
                    <div className="space-y-2">
                      <h4 className="text-sm font-semibold text-primary-dark">
                        Data Duplikat Nama &amp; Sekolah yang Digabungkan ({summary.merged_duplicates.length} guru)
                      </h4>
                      <Table>
                        <thead>
                          <tr>
                            <Th>Nama Guru SMA</Th>
                            <Th>Nama Sekolah SMA</Th>
                            <Th>Baris Digabung</Th>
                            <Th>Jam Mengajar Tertinggi</Th>
                            <Th>Jabatan Tambahan Gabungan</Th>
                          </tr>
                        </thead>
                        <tbody>
                          {summary.merged_duplicates.map((d, i) => (
                            <tr key={i}>
                              <Td className="font-medium">{d.nama}</Td>
                              <Td>{d.sekolah}</Td>
                              <Td><Badge variant="info">{d.count}x → 1</Badge></Td>
                              <Td className="font-mono font-semibold">{d.jam_mengajar}</Td>
                              <Td>{d.jabatan_gabungan || '-'}</Td>
                            </tr>
                          ))}
                        </tbody>
                      </Table>
                    </div>
                  )}

                  {summary.potential_duplicates?.length > 0 && (
                    <div className="space-y-2">
                      <h4 className="text-sm font-semibold text-primary-dark">
                        Potensi Duplikat (Nama &amp; Sekolah Sama)
                      </h4>
                      <Table>
                        <thead>
                          <tr>
                            <Th>Nama Guru SMA</Th>
                            <Th>Nama Sekolah SMA</Th>
                            <Th>Jumlah Kemunculan</Th>
                          </tr>
                        </thead>
                        <tbody>
                          {summary.potential_duplicates.map((d, i) => (
                            <tr key={i}>
                              <Td className="font-medium">{d.nama}</Td>
                              <Td>{d.sekolah}</Td>
                              <Td><Badge variant="warning">{d.count}x</Badge></Td>
                            </tr>
                          ))}
                        </tbody>
                      </Table>
                    </div>
                  )}

                  {summary.excluded_preview?.length > 0 && (
                    <div className="space-y-2">
                      <h4 className="text-sm font-semibold text-primary-dark">
                        Baris yang Dikecualikan ({summary.n_excluded} baris)
                      </h4>
                      <Table>
                        <thead>
                          <tr>
                            <Th>Nama Guru SMA</Th>
                            <Th>Nama Sekolah SMA</Th>
                            <Th>Jam Mengajar</Th>
                            <Th>Alasan</Th>
                          </tr>
                        </thead>
                        <tbody>
                          {summary.excluded_preview.map((r, i) => (
                            <tr key={i}>
                              <Td>{r['Nama Guru SMA'] || '-'}</Td>
                              <Td>{r['Nama Sekolah SMA'] || '-'}</Td>
                              <Td>{r['Jumlah Jam Mengajar/Minggu'] ?? '-'}</Td>
                              <Td><Badge variant="danger">{r._exclude_reason}</Badge></Td>
                            </tr>
                          ))}
                        </tbody>
                      </Table>
                    </div>
                  )}
                </div>
              )}

              {/* ── STEP 3: NORMALIZE ── */}
              {activeTab === 'normalize' && summary && (
                <div className="space-y-6">
                  <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
                    <StatBox label="Jabatan Unik (Mentah)" value={summary.unique_raw_jabatan} />
                    <StatBox label="Jabatan Unik (Hasil)" value={summary.unique_norm_jabatan} />
                    <StatBox label="Cocok Otomatis (Referensi)" value={summary.n_auto_matched_refs ?? summary.unique_norm_jabatan} highlight="info" />
                    <StatBox label="Baris Terpetakan Penuh" value={summary.n_fully_mapped} highlight="success" />
                    <StatBox
                      label="Belum Ditemukan"
                      value={summary.n_has_unmapped}
                      highlight={summary.n_has_unmapped > 0 ? 'warning' : 'success'}
                    />
                  </div>

                  {summary.source_counts && (
                    <div className="flex flex-wrap items-center gap-3 rounded-xl border border-border bg-surface/60 px-4 py-3 text-xs">
                      <span className="font-semibold text-primary-dark">Sumber Pemetaan Token:</span>
                      <Badge variant="success">
                        Referensi Pengguna: {summary.source_counts['REFERENSI PENGGUNA'] ?? 0}
                      </Badge>
                      <Badge variant="info">
                        Alias Pengguna: {summary.source_counts['ALIAS PENGGUNA'] ?? 0}
                      </Badge>
                      <Badge variant="default">
                        Aturan Regex: {summary.source_counts['ATURAN REGEX'] ?? 0}
                      </Badge>
                    </div>
                  )}

                  {summary.unmapped_tokens?.length > 0 ? (
                    <div className="space-y-3">
                      <Alert type="warning" title="Terdapat Jabatan yang Tidak Ditemukan di Data Referensi">
                        Nama jabatan berikut tidak cocok otomatis dengan Data Konversi Jabatan Tambahan maupun kamus alias. Pilih nama jabatan referensi yang sesuai, lalu klik <strong>Jalankan Ulang</strong>.
                      </Alert>
                      <datalist id="canonical-role-suggestions">
                        {roleRefs.map((r) => (
                          <option key={r.id} value={r.nama_jabatan} />
                        ))}
                        <option value="Tidak Ada Jabatan Tambahan" />
                      </datalist>
                      <Table>
                        <thead>
                          <tr>
                            <Th>Token Mentah</Th>
                            <Th>Frekuensi</Th>
                            <Th>Contoh Guru</Th>
                            <Th>Cocokkan ke Referensi Jabatan</Th>
                            <Th className="text-right">Aksi</Th>
                          </tr>
                        </thead>
                        <tbody>
                          {summary.unmapped_tokens.map((tok) => (
                            <tr key={tok.raw}>
                              <Td className="font-semibold">{tok.raw}</Td>
                              <Td><Badge variant="warning">{tok.count} baris</Badge></Td>
                              <Td className="text-xs text-secondary max-w-[200px] truncate">
                                {(tok.examples || []).join(', ')}
                              </Td>
                              <Td>
                                <input
                                  type="text"
                                  list="canonical-role-suggestions"
                                  placeholder="Ketik atau pilih nama kanonik..."
                                  value={aliasInputs[tok.raw] || ''}
                                  onChange={(e) => setAliasInputs((p) => ({ ...p, [tok.raw]: e.target.value }))}
                                  className="h-9 w-full min-w-[220px] rounded-lg border border-border px-3 text-xs text-primary-dark focus:outline-none focus:ring-2 focus:ring-primary/30"
                                />
                              </Td>
                              <Td className="text-right">
                                <Button
                                  size="sm"
                                  loading={savingAlias === tok.raw}
                                  onClick={() => handleSaveAlias(tok.raw)}
                                >
                                  <Plus className="h-3.5 w-3.5" /> Simpan Alias
                                </Button>
                              </Td>
                            </tr>
                          ))}
                        </tbody>
                      </Table>
                    </div>
                  ) : (
                    <Alert type="success" title="Semua Jabatan Terpetakan">
                      Seluruh token jabatan pada dataset berhasil dinormalisasi ke nama kanonik.
                    </Alert>
                  )}

                  {/* Custom Role Aliases List */}
                  {aliases.filter((a) => a.is_active).length > 0 && (
                    <div className="space-y-2">
                      <h4 className="text-sm font-semibold text-primary-dark">
                        Kamus Alias Kustom Tersimpan ({aliases.filter((a) => a.is_active).length})
                      </h4>
                      <Table>
                        <thead>
                          <tr>
                            <Th>Alias</Th>
                            <Th>Nama Kanonik</Th>
                            <Th className="text-right">Hapus</Th>
                          </tr>
                        </thead>
                        <tbody>
                          {aliases.filter((a) => a.is_active).map((a) => (
                            <tr key={a.id}>
                              <Td className="font-mono text-xs">{a.alias}</Td>
                              <Td className="font-medium">{a.canonical}</Td>
                              <Td className="text-right">
                                <Button
                                  size="sm"
                                  variant="ghost"
                                  onClick={() => handleDeleteAlias(a.id)}
                                  className="text-red-600 hover:bg-red-50"
                                >
                                  <Trash2 className="h-3.5 w-3.5" />
                                </Button>
                              </Td>
                            </tr>
                          ))}
                        </tbody>
                      </Table>
                    </div>
                  )}
                </div>
              )}

              {/* ── STEP 4: EQUIVALENCE ── */}
              {activeTab === 'equivalence' && summary && (
                <div className="space-y-6">
                  {/* Formula Banner */}
                  <div className="rounded-xl border border-primary/25 bg-primary/5 p-4 flex flex-col sm:flex-row sm:items-center justify-between gap-3">
                    <div>
                      <p className="text-xs font-semibold uppercase tracking-wide text-primary">
                        Rumus Perhitungan Jam Ekuivalen ({summary.formula_version || 'v2_separated_cap6'})
                      </p>
                      <p className="font-mono text-sm font-bold text-primary-dark mt-1">
                        {summary.formula_text || 'HE_total = HE_khusus + HE_guru_wali + min(6, HE_lainnya)'}
                      </p>
                      <p className="text-xs text-secondary mt-1">
                        Jabatan Khusus (12 jam) dan Guru Wali (2 jam, terpisah dari Wali Kelas) dihitung penuh tanpa batas 6 jam. Batas maksimal 6 jam hanya berlaku untuk akumulasi Jabatan Tambahan Lainnya.
                      </p>
                    </div>
                  </div>

                  {/* Category Stats */}
                  <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
                    <StatBox label="Dapat Dihitung" value={`${summary.n_calculable} / ${summary.rows_out}`} highlight="success" />
                    <StatBox label="Memiliki Jab. Khusus" value={summary.n_with_khusus ?? 0} />
                    <StatBox label="Memiliki Guru Wali" value={summary.n_with_guru_wali ?? 0} />
                    <StatBox
                      label="Terkena Batas 6 Jam"
                      value={summary.n_capped_lainnya ?? 0}
                      highlight={(summary.n_capped_lainnya ?? 0) > 0 ? 'warning' : undefined}
                    />
                    <StatBox
                      label="Referensi Hilang"
                      value={summary.n_missing_refs}
                      highlight={summary.n_missing_refs > 0 ? 'warning' : 'success'}
                    />
                  </div>

                  <div className="grid grid-cols-2 md:grid-cols-6 gap-4">
                    <StatBox label="Tanpa Jabatan (0 jam)" value={summary.n_no_jabatan} />
                    <StatBox label="1 Jabatan" value={summary.n_one_jabatan} />
                    <StatBox label="Multi-Jabatan" value={summary.n_multi_jabatan} />
                    <StatBox label="Jam Min" value={formatNum(summary.jam_min)} />
                    <StatBox label="Jam Rata-rata" value={formatNum(summary.jam_mean)} />
                    <StatBox label="Jam Maks" value={formatNum(summary.jam_max)} />
                  </div>

                  {/* Missing References Warning */}
                  {summary.missing_refs?.length > 0 && (
                    <Alert type="warning" title="Jabatan Belum Memiliki Referensi Jam Ekuivalen">
                      <div className="space-y-2">
                        <p>
                          Jabatan berikut tidak ditemukan pada tabel Konversi Jabatan Tambahan aktif:
                        </p>
                        <ul className="list-disc pl-5 text-xs space-y-1">
                          {summary.missing_refs.map((m) => (
                            <li key={m.jabatan}>
                              <strong>{m.jabatan}</strong> ({m.count} baris)
                            </li>
                          ))}
                        </ul>
                        <div className="pt-1">
                          <Link
                            to="/role-reference"
                            className="inline-flex items-center gap-1.5 font-semibold underline text-yellow-900"
                          >
                            Buka Data Konversi Jabatan Tambahan <ExternalLink className="h-3.5 w-3.5" />
                          </Link>
                        </div>
                      </div>
                    </Alert>
                  )}

                  {/* Unclassified Roles Warning */}
                  {summary.unclassified_roles?.length > 0 && (
                    <Alert type="warning" title="Jabatan Belum Memiliki Kategori">
                      <div className="space-y-2">
                        <p>
                          Jabatan berikut sudah terdaftar tetapi belum diklasifikasikan ke kategori (Jabatan Khusus, Guru Wali, Jabatan Lainnya, atau GPK):
                        </p>
                        <ul className="list-disc pl-5 text-xs space-y-1">
                          {summary.unclassified_roles.map((m) => (
                            <li key={m.jabatan}>
                              <strong>{m.jabatan}</strong> ({m.count} baris)
                            </li>
                          ))}
                        </ul>
                        <div className="pt-1">
                          <Link
                            to="/role-reference"
                            className="inline-flex items-center gap-1.5 font-semibold underline text-yellow-900"
                          >
                            Klasifikasikan di Data Konversi Jabatan <ExternalLink className="h-3.5 w-3.5" />
                          </Link>
                        </div>
                      </div>
                    </Alert>
                  )}

                  {/* Multiple Distinct Special Roles Warning */}
                  {summary.n_multiple_special > 0 && (
                    <Alert type="warning" title={`${summary.n_multiple_special} Guru Memiliki Lebih dari 1 Jabatan Khusus Berbeda`}>
                      <div className="space-y-1.5 text-xs">
                        <p>Sesuai regulasi, guru umumnya hanya memegang satu Jabatan Khusus (12 jam). Mohon tinjau data berikut:</p>
                        {summary.multiple_special_examples?.length > 0 && (
                          <ul className="list-disc pl-5 space-y-0.5">
                            {summary.multiple_special_examples.slice(0, 5).map((ex, idx) => (
                              <li key={idx}>
                                <strong>{ex.nama}</strong> ({ex.sekolah}): {(ex.roles || []).join(', ')}
                              </li>
                            ))}
                          </ul>
                        )}
                      </div>
                    </Alert>
                  )}

                  {/* GPK Verification Warning */}
                  {summary.n_gpk_review > 0 && (
                    <Alert type="warning" title={`${summary.n_gpk_review} Baris Mengandung Guru Pembimbing Khusus (GPK) Belum Terverifikasi`}>
                      <div className="space-y-1.5 text-xs">
                        <p>
                          GPK memperoleh 6 jam ekuivalen hanya jika guru yang bersangkutan merupakan Guru Pendidikan Khusus yang memenuhi syarat (Permendikdasmen 11/2025 Pasal 15 ayat 2).
                        </p>
                        {summary.gpk_examples?.length > 0 && (
                          <ul className="list-disc pl-5 space-y-0.5">
                            {summary.gpk_examples.slice(0, 5).map((ex, idx) => (
                              <li key={idx}>
                                <strong>{ex.nama}</strong> ({ex.sekolah}): {(ex.roles || []).join(', ')}
                              </li>
                            ))}
                          </ul>
                        )}
                        <div className="pt-1">
                          <Link
                            to="/role-reference"
                            className="inline-flex items-center gap-1.5 font-semibold underline text-yellow-900"
                          >
                            Verifikasi GPK di Data Konversi Jabatan <ExternalLink className="h-3.5 w-3.5" />
                          </Link>
                        </div>
                      </div>
                    </Alert>
                  )}

                  {/* Previous vs New Formula Comparison */}
                  {summary.comparison?.has_previous && (
                    <div className="rounded-xl border border-border bg-surface/40 p-4 space-y-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h4 className="text-sm font-semibold text-primary-dark">
                          Perbandingan Hasil Rumus Lama vs Rumus Baru
                        </h4>
                        <span className="text-xs text-secondary">
                          {summary.comparison.n_changed} dari {summary.comparison.n_total} guru mengalami perubahan nilai
                        </span>
                      </div>
                      <div className="grid grid-cols-3 gap-3 text-xs">
                        <div className="rounded-lg bg-white border border-border p-3">
                          <p className="text-secondary">Rata-rata Lama</p>
                          <p className="font-mono font-bold text-primary-dark text-sm mt-0.5">{formatNum(summary.comparison.old_mean)} jam</p>
                        </div>
                        <div className="rounded-lg bg-white border border-border p-3">
                          <p className="text-secondary">Rata-rata Baru</p>
                          <p className="font-mono font-bold text-primary-dark text-sm mt-0.5">{formatNum(summary.comparison.new_mean)} jam</p>
                        </div>
                        <div className="rounded-lg bg-white border border-border p-3">
                          <p className="text-secondary">Selisih Rata-rata</p>
                          <p className="font-mono font-bold text-primary text-sm mt-0.5">
                            {summary.comparison.diff_mean >= 0 ? '+' : ''}{formatNum(summary.comparison.diff_mean)} jam
                          </p>
                        </div>
                      </div>
                      {summary.comparison.changed_examples?.length > 0 && (
                        <div className="max-h-56 overflow-auto rounded-lg border border-border bg-white">
                          <Table>
                            <thead>
                              <tr>
                                <Th>Nama Guru</Th>
                                <Th>Jabatan Tambahan</Th>
                                <Th>Lama</Th>
                                <Th>Baru</Th>
                                <Th>Selisih</Th>
                                <Th>Rumus Baru</Th>
                              </tr>
                            </thead>
                            <tbody>
                              {summary.comparison.changed_examples.slice(0, 10).map((ex, i) => (
                                <tr key={i}>
                                  <Td className="font-medium whitespace-nowrap">{ex.nama}</Td>
                                  <Td className="text-xs max-w-[200px] truncate" title={ex.jabatan}>{ex.jabatan}</Td>
                                  <Td className="font-mono">{ex.jam_lama}</Td>
                                  <Td className="font-mono font-semibold text-primary-dark">{ex.jam_baru}</Td>
                                  <Td className={clsx('font-mono font-semibold', ex.selisih > 0 ? 'text-green-700' : 'text-red-600')}>
                                    {ex.selisih > 0 ? `+${ex.selisih}` : ex.selisih}
                                  </Td>
                                  <Td className="font-mono text-xs">{ex.rumus_baru}</Td>
                                </tr>
                              ))}
                            </tbody>
                          </Table>
                        </div>
                      )}
                    </div>
                  )}

                  {/* Categorized Breakdown Preview Table */}
                  {previewData?.rows?.length > 0 && (
                    <div className="space-y-2">
                      <h4 className="text-sm font-semibold text-primary-dark">
                        Rincian Perhitungan Per Kategori (Sampel Data)
                      </h4>
                      <div className="max-h-80 overflow-auto rounded-lg border border-border">
                        <Table>
                          <thead>
                            <tr>
                              <Th>Nama Guru</Th>
                              <Th>Jabatan Khusus (HE)</Th>
                              <Th>Guru Wali (HE)</Th>
                              <Th>Jabatan Lainnya (Raw → Cap 6)</Th>
                              <Th>Total HE</Th>
                              <Th>Rumus</Th>
                              <Th>Detail</Th>
                            </tr>
                          </thead>
                          <tbody>
                            {previewData.rows.slice(0, 25).map((row, idx) => (
                              <tr key={idx}>
                                <Td className="font-medium whitespace-nowrap">{row['Nama Lengkap'] || row.nama || '-'}</Td>
                                <Td className="text-xs">
                                  <span className="font-mono font-semibold">{row.he_khusus ?? 0}</span>
                                  {row['Jabatan Khusus'] && row['Jabatan Khusus'] !== '-' && (
                                    <span className="block text-secondary truncate max-w-[160px]" title={row['Jabatan Khusus']}>
                                      {row['Jabatan Khusus']}
                                    </span>
                                  )}
                                </Td>
                                <Td className="text-xs font-mono">
                                  {row.he_guru_wali ?? 0}
                                  {row['Guru Wali'] && row['Guru Wali'] !== '-' && (
                                    <span className="block text-teal-700 font-sans">Ya</span>
                                  )}
                                </Td>
                                <Td className="text-xs">
                                  <span className="font-mono">
                                    {row.he_lainnya_raw ?? 0} → <strong>{row.he_lainnya_capped ?? 0}</strong>
                                  </span>
                                  {row['Jabatan Tambahan Lainnya'] && row['Jabatan Tambahan Lainnya'] !== '-' && (
                                    <span className="block text-secondary truncate max-w-[180px]" title={row['Jabatan Tambahan Lainnya']}>
                                      {row['Jabatan Tambahan Lainnya']}
                                    </span>
                                  )}
                                </Td>
                                <Td className="font-mono font-bold text-primary-dark">
                                  {row['Jam Ekuivalen Tugas Tambahan'] ?? '-'}
                                </Td>
                                <Td className="font-mono text-xs whitespace-nowrap">{row.jam_ekuivalen_rumus || '-'}</Td>
                                <Td>
                                  <button
                                    type="button"
                                    onClick={() => setEqDetailRow(row)}
                                    className="text-xs font-medium text-primary hover:underline whitespace-nowrap"
                                  >
                                    Lihat Detail
                                  </button>
                                </Td>
                              </tr>
                            ))}
                          </tbody>
                        </Table>
                      </div>
                    </div>
                  )}

                  {summary.ref_snapshot && (() => {
                    const snapItems = Array.isArray(summary.ref_snapshot?.normalized_refs)
                      ? summary.ref_snapshot.normalized_refs.map((item) => [
                          item.posisi_detail,
                          item.jam_ekuivalen,
                        ])
                      : Object.entries(summary.ref_snapshot).filter(
                          ([, val]) => typeof val === 'number' || typeof val === 'string'
                        )
                    if (snapItems.length === 0) return null
                    return (
                      <div className="space-y-2">
                        <h4 className="text-sm font-semibold text-primary-dark">
                          Snapshot Referensi Jabatan yang Digunakan ({snapItems.length} jabatan)
                        </h4>
                        <div className="flex flex-wrap gap-2">
                          {snapItems.map(([jab, jam]) => (
                            <span
                              key={jab}
                              className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-surface px-3 py-1.5 text-xs text-primary-dark"
                            >
                              <span className="font-medium">{jab}</span>
                              <Badge variant="admin">{jam} jam</Badge>
                            </span>
                          ))}
                        </div>
                      </div>
                    )
                  })()}
                </div>
              )}

              {/* ── STEP 5: OUTLIER ── */}
              {activeTab === 'outlier' && summary && (
                <div className="space-y-6">
                  <Alert type="info" title="Catatan Metodologi">
                    Identifikasi outlier menggunakan metode IQR hanya menandai data (flagging) untuk transparansi analisis tanpa menghapus atau mengubah nilai asli guru.
                  </Alert>

                  <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                    <StatBox label="Baris Dianalisis" value={summary.n_working_rows} />
                    <StatBox
                      label="Total Baris Terdeteksi Outlier"
                      value={summary.n_outlier_total}
                      highlight={summary.n_outlier_total > 0 ? 'warning' : 'success'}
                    />
                    <StatBox
                      label="Outlier Jam Mengajar"
                      value={`${summary.jam_mengajar?.n_outlier ?? 0} (${summary.jam_mengajar?.pct_outlier ?? 0}%)`}
                    />
                    <StatBox
                      label="Outlier Jam Ekuivalen"
                      value={`${summary.jam_ekuivalen?.n_outlier ?? 0} (${summary.jam_ekuivalen?.pct_outlier ?? 0}%)`}
                    />
                  </div>

                  {/* IQR Summary Table & Chart */}
                  <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
                    <div className="space-y-2">
                      <h4 className="text-sm font-semibold text-primary-dark">Statistik Kuartil &amp; Batas IQR</h4>
                      <Table>
                        <thead>
                          <tr>
                            <Th>Metrik</Th>
                            <Th>Jam Mengajar/Minggu</Th>
                            <Th>Jam Ekuivalen Tugas Tambahan</Th>
                          </tr>
                        </thead>
                        <tbody>
                          {[
                            ['Minimum', 'min'],
                            ['Kuartil 1 (Q1)', 'q1'],
                            ['Median (Q2)', 'median'],
                            ['Kuartil 3 (Q3)', 'q3'],
                            ['IQR (Q3 - Q1)', 'iqr'],
                            ['Batas Bawah (Q1 - 1.5*IQR)', 'lower_bound'],
                            ['Batas Atas (Q3 + 1.5*IQR)', 'upper_bound'],
                          ].map(([label, key]) => (
                            <tr key={key}>
                              <Td className="font-medium">{label}</Td>
                              <Td>{formatNum(summary.jam_mengajar?.[key])}</Td>
                              <Td>{formatNum(summary.jam_ekuivalen?.[key])}</Td>
                            </tr>
                          ))}
                        </tbody>
                      </Table>
                    </div>

                    <div className="rounded-xl border border-border p-4 bg-white">
                      <h4 className="text-sm font-semibold text-primary-dark mb-3 flex items-center gap-2">
                        <BarChart2 className="h-4 w-4 text-primary" />
                        Perbandingan Sebaran Q1, Median, Q3 &amp; Batas Atas
                      </h4>
                      <div className="h-72">
                        <ResponsiveContainer width="100%" height="100%">
                          <BarChart
                            data={[
                              {
                                name: 'Jam Mengajar',
                                Q1: summary.jam_mengajar?.q1 ?? 0,
                                Median: summary.jam_mengajar?.median ?? 0,
                                Q3: summary.jam_mengajar?.q3 ?? 0,
                                'Batas Atas': summary.jam_mengajar?.upper_bound ?? 0,
                              },
                              {
                                name: 'Jam Ekuivalen',
                                Q1: summary.jam_ekuivalen?.q1 ?? 0,
                                Median: summary.jam_ekuivalen?.median ?? 0,
                                Q3: summary.jam_ekuivalen?.q3 ?? 0,
                                'Batas Atas': summary.jam_ekuivalen?.upper_bound ?? 0,
                              },
                            ]}
                          >
                            <CartesianGrid strokeDasharray="3 3" stroke="#E5ECE8" />
                            <XAxis dataKey="name" tick={{ fontSize: 12 }} />
                            <YAxis tick={{ fontSize: 12 }} />
                            <Tooltip />
                            <Legend wrapperStyle={{ fontSize: 12 }} />
                            <Bar dataKey="Q1" fill="#84B39A" radius={[4, 4, 0, 0]} />
                            <Bar dataKey="Median" fill="#406D5A" radius={[4, 4, 0, 0]} />
                            <Bar dataKey="Q3" fill="#24342E" radius={[4, 4, 0, 0]} />
                            <Bar dataKey="Batas Atas" fill="#F7DA88" radius={[4, 4, 0, 0]} />
                          </BarChart>
                        </ResponsiveContainer>
                      </div>
                    </div>
                  </div>

                  {summary.outlier_records?.length > 0 && (
                    <div className="space-y-2">
                      <h4 className="text-sm font-semibold text-primary-dark">
                        Daftar Data Terdeteksi Outlier ({summary.outlier_records.length} baris)
                      </h4>
                      <Table>
                        <thead>
                          <tr>
                            <Th>Nama Guru SMA</Th>
                            <Th>Nama Sekolah SMA</Th>
                            <Th>Jam Mengajar</Th>
                            <Th>Jam Ekuivalen</Th>
                            <Th>Keterangan</Th>
                          </tr>
                        </thead>
                        <tbody>
                          {summary.outlier_records.slice(0, 50).map((r, i) => (
                            <tr key={i}>
                              <Td className="font-medium">{r['Nama Guru SMA']}</Td>
                              <Td>{r['Nama Sekolah SMA']}</Td>
                              <Td>{formatNum(r['Jumlah Jam Mengajar/Minggu'])}</Td>
                              <Td>{formatNum(r['Jam Ekuivalen Tugas Tambahan'])}</Td>
                              <Td className="flex gap-1.5 flex-wrap">
                                {r.is_outlier_jam && <Badge variant="warning">Outlier Jam Mengajar</Badge>}
                                {r.is_outlier_ekuivalen && <Badge variant="warning">Outlier Jam Ekuivalen</Badge>}
                              </Td>
                            </tr>
                          ))}
                        </tbody>
                      </Table>
                    </div>
                  )}
                </div>
              )}

              {/* ── STEP 6: TRANSFORM ── */}
              {activeTab === 'transform' && summary && (
                <div className="space-y-6">
                  <div className="grid grid-cols-2 md:grid-cols-3 gap-4">
                    <StatBox label="Baris Ditransformasi" value={summary.n_transformed} highlight="success" />
                    <StatBox
                      label="Mean Sqrt Jam Mengajar"
                      value={formatNum(summary.jam_mengajar_after?.mean, 4)}
                      sub={`Sebelum: ${formatNum(summary.jam_mengajar_before?.mean, 2)}`}
                    />
                    <StatBox
                      label="Mean Sqrt Jam Ekuivalen"
                      value={formatNum(summary.jam_ekuivalen_after?.mean, 4)}
                      sub={`Sebelum: ${formatNum(summary.jam_ekuivalen_before?.mean, 2)}`}
                    />
                  </div>

                  {/* Stats Comparison Table */}
                  <div className="space-y-2">
                    <h4 className="text-sm font-semibold text-primary-dark">Perbandingan Statistik Sebelum vs Sesudah Transformasi Square Root</h4>
                    <Table>
                      <thead>
                        <tr>
                          <Th>Variabel</Th>
                          <Th>Min (Asli → Sqrt)</Th>
                          <Th>Max (Asli → Sqrt)</Th>
                          <Th>Mean (Asli → Sqrt)</Th>
                          <Th>Std Dev (Asli → Sqrt)</Th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr>
                          <Td className="font-semibold">Jam Mengajar/Minggu</Td>
                          <Td>{formatNum(summary.jam_mengajar_before?.min)} → {formatNum(summary.jam_mengajar_after?.min, 3)}</Td>
                          <Td>{formatNum(summary.jam_mengajar_before?.max)} → {formatNum(summary.jam_mengajar_after?.max, 3)}</Td>
                          <Td>{formatNum(summary.jam_mengajar_before?.mean)} → {formatNum(summary.jam_mengajar_after?.mean, 3)}</Td>
                          <Td>{formatNum(summary.jam_mengajar_before?.std)} → {formatNum(summary.jam_mengajar_after?.std, 3)}</Td>
                        </tr>
                        <tr>
                          <Td className="font-semibold">Jam Ekuivalen Tugas Tambahan</Td>
                          <Td>{formatNum(summary.jam_ekuivalen_before?.min)} → {formatNum(summary.jam_ekuivalen_after?.min, 3)}</Td>
                          <Td>{formatNum(summary.jam_ekuivalen_before?.max)} → {formatNum(summary.jam_ekuivalen_after?.max, 3)}</Td>
                          <Td>{formatNum(summary.jam_ekuivalen_before?.mean)} → {formatNum(summary.jam_ekuivalen_after?.mean, 3)}</Td>
                          <Td>{formatNum(summary.jam_ekuivalen_before?.std)} → {formatNum(summary.jam_ekuivalen_after?.std, 3)}</Td>
                        </tr>
                      </tbody>
                    </Table>
                  </div>

                  {/* Histograms Before vs After */}
                  {summary.histograms && (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                      {[
                        ['Distribusi Jam Mengajar (Sebelum Sqrt)', summary.histograms.jam_mengajar_before, '#84B39A'],
                        ['Distribusi Jam Mengajar (Sesudah Sqrt)', summary.histograms.jam_mengajar_after, '#406D5A'],
                        ['Distribusi Jam Ekuivalen (Sebelum Sqrt)', summary.histograms.jam_ekuivalen_before, '#F7DA88'],
                        ['Distribusi Jam Ekuivalen (Sesudah Sqrt)', summary.histograms.jam_ekuivalen_after, '#24342E'],
                      ].map(([title, histData, color]) => (
                        <div key={title} className="rounded-xl border border-border p-4 bg-white">
                          <h5 className="text-xs font-semibold text-primary-dark mb-3">{title}</h5>
                          <div className="h-52">
                            <ResponsiveContainer width="100%" height="100%">
                              <BarChart data={histData || []}>
                                <CartesianGrid strokeDasharray="3 3" stroke="#E5ECE8" />
                                <XAxis dataKey="bin" tick={{ fontSize: 10 }} interval={0} angle={-20} textAnchor="end" height={45} />
                                <YAxis tick={{ fontSize: 11 }} />
                                <Tooltip />
                                <Bar dataKey="count" name="Jumlah Guru" fill={color} radius={[4, 4, 0, 0]} />
                              </BarChart>
                            </ResponsiveContainer>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}

              {/* ── STEP 7: STANDARDIZE ── */}
              {activeTab === 'standardize' && summary && (
                <div className="space-y-6">
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
                    <StatBox label="Data Terstandardisasi" value={summary.n_standardized} highlight="success" />
                    <StatBox label="Baris Final Siap Clustering" value={summary.rows_out} highlight="success" />
                    <StatBox
                      label="Scaler Mean (Mengajar / Ekuiv)"
                      value={`${formatNum(summary.scaler_params?.mean_sqrt_jam_mengajar, 3)} / ${formatNum(summary.scaler_params?.mean_sqrt_jam_ekuivalen, 3)}`}
                    />
                    <StatBox
                      label="Scaler Std (Mengajar / Ekuiv)"
                      value={`${formatNum(summary.scaler_params?.std_sqrt_jam_mengajar, 3)} / ${formatNum(summary.scaler_params?.std_sqrt_jam_ekuivalen, 3)}`}
                    />
                  </div>

                  <div className="space-y-2">
                    <h4 className="text-sm font-semibold text-primary-dark">Verifikasi Standardisasi Z-Score (Mean ≈ 0, Std ≈ 1)</h4>
                    <Table>
                      <thead>
                        <tr>
                          <Th>Variabel</Th>
                          <Th>Mean Sebelum (Sqrt)</Th>
                          <Th>Std Sebelum (Sqrt)</Th>
                          <Th>Mean Sesudah (Z-Score)</Th>
                          <Th>Std Sesudah (Z-Score)</Th>
                        </tr>
                      </thead>
                      <tbody>
                        <tr>
                          <Td className="font-semibold">z_jam_mengajar</Td>
                          <Td>{formatNum(summary.jam_mengajar?.before_mean, 4)}</Td>
                          <Td>{formatNum(summary.jam_mengajar?.before_std, 4)}</Td>
                          <Td className="font-semibold text-primary">{formatNum(summary.jam_mengajar?.after_mean, 4)}</Td>
                          <Td className="font-semibold text-primary">{formatNum(summary.jam_mengajar?.after_std, 4)}</Td>
                        </tr>
                        <tr>
                          <Td className="font-semibold">z_jam_ekuivalen</Td>
                          <Td>{formatNum(summary.jam_ekuivalen?.before_mean, 4)}</Td>
                          <Td>{formatNum(summary.jam_ekuivalen?.before_std, 4)}</Td>
                          <Td className="font-semibold text-primary">{formatNum(summary.jam_ekuivalen?.after_mean, 4)}</Td>
                          <Td className="font-semibold text-primary">{formatNum(summary.jam_ekuivalen?.after_std, 4)}</Td>
                        </tr>
                      </tbody>
                    </Table>
                  </div>
                </div>
              )}

              {/* Preview Table for Current Step */}
              {activeStepRec && activeStatus !== 'pending' && activeStatus !== 'failed' && (
                <div className="pt-4 border-t border-border space-y-3">
                  <div className="flex items-center gap-2">
                    <TableIcon className="h-4 w-4 text-primary" />
                    <h4 className="text-sm font-semibold text-primary-dark">
                      Preview Data Hasil Tahap {activeStepDef.title}
                    </h4>
                  </div>
                  <StepPreviewTable
                    preview={previewData}
                    loading={loadingPreview}
                    highlightCols={
                      activeTab === 'normalize' ? ['jabatan_normalized', 'jabatan_unmapped'] :
                      activeTab === 'equivalence' ? ['he_khusus', 'he_guru_wali', 'he_lainnya_capped', 'Jam Ekuivalen Tugas Tambahan', 'jam_ekuivalen_rumus'] :
                      activeTab === 'outlier' ? ['is_outlier', 'is_outlier_jam', 'is_outlier_ekuivalen'] :
                      activeTab === 'transform' ? ['sqrt_jam_mengajar', 'sqrt_jam_ekuivalen'] :
                      activeTab === 'standardize' ? ['z_jam_mengajar', 'z_jam_ekuivalen'] :
                      []
                    }
                  />
                </div>
              )}

              {/* Bottom Step Navigation */}
              <div className="flex items-center justify-between pt-4 border-t border-border">
                <Button
                  variant="outline"
                  disabled={activeStepIdx <= 0}
                  onClick={() => setActiveTab(STEPS[activeStepIdx - 1].key)}
                >
                  <ChevronLeft className="h-4 w-4" /> Kembali
                </Button>
                <Button
                  variant="primary"
                  onClick={() => {
                    if (activeTab === 'standardize') {
                      navigate('/clustering')
                    } else {
                      setActiveTab(STEPS[activeStepIdx + 1].key)
                    }
                  }}
                >
                  Lanjut ke Tahap Berikutnya <ChevronRight className="h-4 w-4" />
                </Button>
              </div>
            </CardContent>
          </Card>

          {/* ── FINAL DATASET SECTION (shown when Standardize completes) ── */}
          {activeTab === 'standardize' && activeStatus === 'completed' && (
            <Card className="border-primary/40">
              <CardHeader className="flex-col sm:flex-row sm:items-center gap-4 bg-primary/5">
                <div>
                  <div className="flex items-center gap-2">
                    <CheckCircle className="h-5 w-5 text-green-600" />
                    <h3 className="text-lg font-bold text-primary-dark">
                      Dataset Final Siap Clustering
                    </h3>
                  </div>
                  <p className="text-xs text-secondary mt-1">
                    Seluruh tahapan preprocessing selesai. Dataset final dengan fitur <code>z_jam_mengajar</code> dan <code>z_jam_ekuivalen</code> siap digunakan pada tahap K-Means Clustering.
                  </p>
                </div>
                <div className="flex items-center gap-2 flex-wrap">
                  <Button
                    variant="outline"
                    size="sm"
                    loading={downloading === 'csv'}
                    onClick={() => handleDownload('csv')}
                  >
                    <Download className="h-4 w-4" /> Export CSV Final
                  </Button>
                  <Button
                    variant="primary"
                    size="sm"
                    loading={downloading === 'excel'}
                    onClick={() => handleDownload('excel')}
                  >
                    <FileSpreadsheet className="h-4 w-4" /> Export Excel (Multi-Sheet)
                  </Button>
                </div>
              </CardHeader>

              <CardContent className="space-y-6">
                {loadingFinal ? (
                  <div className="flex justify-center py-8"><Spinner /></div>
                ) : finalData ? (
                  <>
                    <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
                      <StatBox label="Baris Awal" value={finalData.summary?.rows_initial} />
                      <StatBox label="Setelah Pembersihan" value={finalData.summary?.rows_after_clean} />
                      <StatBox label="Baris Dikecualikan" value={finalData.summary?.rows_excluded} />
                      <StatBox label="Outlier Ditandai" value={finalData.summary?.n_outlier_flagged} />
                      <StatBox label="Dataset Final" value={finalData.row_count} highlight="success" />
                    </div>

                    {/* Scatter Plot Z-Score */}
                    <div className="rounded-xl border border-border p-4 bg-white">
                      <h4 className="text-sm font-semibold text-primary-dark mb-1">
                        Sebaran Data Terstandardisasi (Z-Score)
                      </h4>
                      <p className="text-xs text-secondary mb-4">
                        Sumbu X: <code>z_jam_mengajar</code> • Sumbu Y: <code>z_jam_ekuivalen</code>
                      </p>
                      <div className="h-80">
                        <ResponsiveContainer width="100%" height="100%">
                          <ScatterChart margin={{ top: 10, right: 20, bottom: 20, left: 10 }}>
                            <CartesianGrid strokeDasharray="3 3" stroke="#E5ECE8" />
                            <XAxis
                              type="number"
                              dataKey="z_jam_mengajar"
                              name="Z Jam Mengajar"
                              tick={{ fontSize: 12 }}
                              label={{ value: 'z_jam_mengajar', position: 'bottom', fontSize: 12 }}
                            />
                            <YAxis
                              type="number"
                              dataKey="z_jam_ekuivalen"
                              name="Z Jam Ekuivalen"
                              tick={{ fontSize: 12 }}
                              label={{ value: 'z_jam_ekuivalen', angle: -90, position: 'insideLeft', fontSize: 12 }}
                            />
                            <ZAxis range={[45, 45]} />
                            <ReferenceLine x={0} stroke="#C3D0C9" strokeDasharray="4 4" />
                            <ReferenceLine y={0} stroke="#C3D0C9" strokeDasharray="4 4" />
                            <Tooltip cursor={{ strokeDasharray: '3 3' }} />
                            <Scatter
                              name="Guru"
                              data={finalData.scatter_data}
                              fill="#406D5A"
                              fillOpacity={0.75}
                            />
                          </ScatterChart>
                        </ResponsiveContainer>
                      </div>
                    </div>
                  </>
                ) : (
                  <Alert type="warning">Data final tidak dapat dimuat.</Alert>
                )}
              </CardContent>
            </Card>
          )}
        </div>
      )}

      {/* Delete Analysis Modal */}
      <Modal
        open={!!deleteAnalysisTarget}
        onClose={() => { if (!deletingAnalysis) setDeleteAnalysisTarget(null) }}
        title="Hapus Analisis Preprocessing"
        maxWidth="max-w-md"
      >
        <div className="space-y-4">
          <p className="text-sm text-primary-dark">
            Apakah Anda yakin ingin menghapus analisis{' '}
            <strong>{deleteAnalysisTarget?.name}</strong>?
          </p>
          <p className="text-xs text-secondary">
            Menghapus analisis ini juga akan menghapus seluruh tahapan preprocessing,
            riwayat clustering, hasil evaluasi silhouette, dan akses pengguna terkait.
          </p>
          <div className="flex justify-end gap-2 pt-2 border-t border-border">
            <Button
              variant="outline"
              size="sm"
              onClick={() => setDeleteAnalysisTarget(null)}
              disabled={deletingAnalysis}
            >
              Batal
            </Button>
            <Button
              variant="danger"
              size="sm"
              loading={deletingAnalysis}
              onClick={handleConfirmDeleteAnalysis}
            >
              Hapus
            </Button>
          </div>
        </div>
      </Modal>

      {/* Equivalence Detail Modal */}
      <Modal
        open={!!eqDetailRow}
        onClose={() => setEqDetailRow(null)}
        title={`Rincian Jam Ekuivalen — ${eqDetailRow?.['Nama Lengkap'] || eqDetailRow?.nama || 'Guru'}`}
      >
        {eqDetailRow && (
          <div className="space-y-4 text-sm">
            <div className="rounded-lg bg-surface p-3 space-y-1 text-xs">
              <p><span className="text-secondary">Sekolah:</span> <strong>{eqDetailRow['Unit Kerja / Sekolah'] || '-'}</strong></p>
              <p><span className="text-secondary">Jabatan Asli:</span> {eqDetailRow['Jabatan Tambahan'] || '-'}</p>
              <p><span className="text-secondary">Rumus:</span> <code className="font-mono font-semibold text-primary-dark">{eqDetailRow.jam_ekuivalen_rumus || '-'}</code></p>
            </div>
            <pre className="whitespace-pre-wrap rounded-lg border border-border bg-white p-3 font-mono text-xs text-primary-dark leading-relaxed">
              {eqDetailRow.jam_ekuivalen_detail || '-'}
            </pre>
            <div className="flex justify-end">
              <Button variant="outline" size="sm" onClick={() => setEqDetailRow(null)}>
                Tutup
              </Button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  )
}
