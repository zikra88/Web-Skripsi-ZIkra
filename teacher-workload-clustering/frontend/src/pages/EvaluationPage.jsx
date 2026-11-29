/**
 * Silhouette Score Evaluation Page.
 * Measures quality of K-Means clustering results (K=3: C1, C2, C3) using
 * sklearn.metrics.silhouette_score and silhouette_samples with Euclidean distance
 * on standardized features (z_jam_mengajar, z_jam_ekuivalen).
 */
import React, { useState, useEffect, useCallback, useRef, useMemo } from 'react'
import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip as RechartsTooltip,
  ResponsiveContainer, Cell, ReferenceLine,
} from 'recharts'
import {
  useReactTable,
  getCoreRowModel,
  flexRender,
} from '@tanstack/react-table'
import {
  AlertTriangle, Loader2, RefreshCw, Download, Info,
  ChevronLeft, ChevronRight, Search, TrendingUp, Users, Award,
  BarChart2, FileText, Eye, Play, ArrowUpDown, ArrowUp, ArrowDown,
  Layers, FileSpreadsheet,
} from 'lucide-react'
import { useAuth } from '../hooks/useAuth'
import evaluationService from '../services/evaluationService'
import {
  Button, Card, CardHeader, CardContent, Badge,
  Alert, Spinner, Modal, Table, Th, Td,
} from '../components/ui'

// ─────────────────────── constants ──────────────────────────────

const CLUSTER_COLORS = { C1: '#406D5A', C2: '#F7DA88', C3: '#84B39A' }
const CLUSTER_TEXT   = { C1: '#FFFFFF', C2: '#24342E', C3: '#24342E' }
const PRIMARY        = '#24342E'

const TABS = [
  { id: 'summary',        label: 'Ringkasan',         icon: Award },
  { id: 'plot',           label: 'Silhouette Plot',   icon: BarChart2 },
  { id: 'statistics',     label: 'Statistik Cluster', icon: TrendingUp },
  { id: 'detail',         label: 'Detail Hasil',      icon: FileText },
  { id: 'interpretation', label: 'Interpretasi',      icon: Info },
  { id: 'export',         label: 'Ekspor',            icon: Download },
]

// ─────────────────────── helpers ────────────────────────────────

function fmtDate(iso) {
  if (!iso) return '—'
  try {
    return new Date(iso).toLocaleString('id-ID', {
      day: '2-digit', month: 'short', year: 'numeric',
      hour: '2-digit', minute: '2-digit',
    })
  } catch {
    return iso
  }
}

function fmtScore(val, digits = 4) {
  if (val == null || Number.isNaN(Number(val))) return '—'
  return Number(val).toFixed(digits)
}

function silhouetteColorClass(val) {
  if (val == null) return 'text-gray-500'
  if (val < 0)     return 'text-red-600'
  if (val < 0.25)  return 'text-amber-600'
  return 'text-emerald-600'
}

function silhouetteKet(val) {
  if (val == null) return '—'
  if (val < 0)     return 'Indikasi penempatan kurang sesuai'
  if (val < 0.25)  return 'Mendekati batas antarcluster'
  return 'Sesuai dengan cluster saat ini'
}

function downloadBlob(data, filename, mime) {
  const url = URL.createObjectURL(new Blob([data], { type: mime }))
  const a   = document.createElement('a')
  a.href     = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}

function StatusBadge({ status }) {
  const map = {
    pending:   { variant: 'default', label: 'Menunggu' },
    running:   { variant: 'info',    label: 'Memproses' },
    completed: { variant: 'success', label: 'Selesai' },
    failed:    { variant: 'danger',  label: 'Gagal' },
  }
  const meta = map[status] || { variant: 'default', label: status || 'Belum Dievaluasi' }
  return <Badge variant={meta.variant}>{meta.label}</Badge>
}

function ClusterPill({ label }) {
  if (!label) return null
  return (
    <span
      className="inline-flex items-center px-2.5 py-0.5 rounded-full text-xs font-bold"
      style={{
        backgroundColor: CLUSTER_COLORS[label] || '#E5EAE7',
        color: CLUSTER_TEXT[label] || '#24342E',
      }}
    >
      {label}
    </span>
  )
}

// ─────────────────────── Silhouette SVG Plot ────────────────────

function SilhouettePlot({ plotData }) {
  const [tooltip, setTooltip] = useState(null)
  const svgRef = useRef(null)

  if (!plotData) {
    return (
      <div className="flex justify-center py-10">
        <Spinner />
      </div>
    )
  }

  const { overall_score, groups } = plotData
  const BAR_H  = 7
  const GAP    = 22
  const MARGIN = { left: 64, right: 44, top: 24, bottom: 40 }
  const WIDTH  = 720
  const X_MIN  = -1
  const X_MAX  = 1

  const sections = []
  let yOffset = MARGIN.top
  for (const lbl of ['C1', 'C2', 'C3']) {
    const bars = (groups?.[lbl] || [])
      .slice()
      .sort((a, b) => a.silhouette_value - b.silhouette_value)
    sections.push({ label: lbl, bars, yStart: yOffset })
    yOffset += Math.max(bars.length, 1) * BAR_H + GAP
  }

  const totalH = Math.max(yOffset + MARGIN.bottom, 180)
  const plotW  = WIDTH - MARGIN.left - MARGIN.right

  const xScale = (v) => MARGIN.left + ((v - X_MIN) / (X_MAX - X_MIN)) * plotW
  const x0       = xScale(0)
  const xOverall = xScale(overall_score ?? 0)

  return (
    <div className="relative inline-block min-w-full">
      <svg
        ref={svgRef}
        width={WIDTH}
        height={totalH}
        className="mx-auto block select-none"
        onMouseLeave={() => setTooltip(null)}
      >
        {/* Grid & X-axis ticks */}
        {[-1, -0.5, 0, 0.5, 1].map((tick) => {
          const xp = xScale(tick)
          return (
            <g key={tick}>
              <line
                x1={xp}
                y1={MARGIN.top - 10}
                x2={xp}
                y2={totalH - MARGIN.bottom}
                stroke="#E5E7EB"
                strokeWidth={1}
              />
              <text
                x={xp}
                y={totalH - MARGIN.bottom + 15}
                textAnchor="middle"
                fontSize={11}
                fill="#6B7280"
              >
                {tick}
              </text>
            </g>
          )
        })}

        {/* Zero reference line */}
        <line
          x1={x0}
          y1={MARGIN.top - 10}
          x2={x0}
          y2={totalH - MARGIN.bottom}
          stroke="#9CA3AF"
          strokeWidth={1}
          strokeDasharray="4,3"
        />

        {/* Overall silhouette score vertical dashed line */}
        {overall_score != null && (
          <>
            <line
              x1={xOverall}
              y1={MARGIN.top - 10}
              x2={xOverall}
              y2={totalH - MARGIN.bottom}
              stroke={PRIMARY}
              strokeWidth={1.75}
              strokeDasharray="6,3"
            />
            <text
              x={xOverall + 4}
              y={MARGIN.top - 12}
              fontSize={10}
              fill={PRIMARY}
              fontWeight={700}
            >
              Rata-rata: {fmtScore(overall_score)}
            </text>
          </>
        )}

        {/* Cluster bars */}
        {sections.map((section) => {
          const color = CLUSTER_COLORS[section.label]
          const labelColor = section.label === 'C2' ? '#9A7B16' : color
          return (
            <g key={section.label}>
              <text
                x={MARGIN.left - 8}
                y={section.yStart + (Math.max(section.bars.length, 1) * BAR_H) / 2}
                textAnchor="end"
                dominantBaseline="middle"
                fontSize={12}
                fontWeight={700}
                fill={labelColor}
              >
                {section.label}
              </text>
              {section.bars.map((bar, i) => {
                const y    = section.yStart + i * BAR_H
                const val  = bar.silhouette_value
                const barW = Math.max(Math.abs(xScale(val) - x0), 1)
                const xBar = val >= 0 ? x0 : xScale(val)
                const fillColor = val < 0 ? '#EF4444' : color
                return (
                  <rect
                    key={`${section.label}-${bar.row_index}-${i}`}
                    x={xBar}
                    y={y}
                    width={barW}
                    height={Math.max(BAR_H - 1.5, 2)}
                    fill={fillColor}
                    opacity={0.9}
                    rx={1}
                    className="cursor-pointer transition-opacity hover:opacity-100"
                    onMouseEnter={(e) => {
                      const rect = svgRef.current?.getBoundingClientRect()
                      if (!rect) return
                      setTooltip({
                        x: Math.min(e.clientX - rect.left + 12, WIDTH - 230),
                        y: Math.max(e.clientY - rect.top - 10, 8),
                        bar,
                      })
                    }}
                  />
                )
              })}
            </g>
          )
        })}

        {/* X-axis label */}
        <text
          x={WIDTH / 2}
          y={totalH - 6}
          textAnchor="middle"
          fontSize={11}
          fill="#6B7280"
        >
          Nilai Silhouette Coefficient (-1 hingga +1)
        </text>
      </svg>

      {tooltip && (
        <div
          className="absolute z-30 pointer-events-none rounded-lg bg-gray-900 text-white px-3 py-2 text-xs shadow-lg max-w-[260px]"
          style={{ left: tooltip.x, top: tooltip.y }}
        >
          <div className="font-semibold truncate">{tooltip.bar.nama_guru || '—'}</div>
          <div className="text-gray-300 truncate">{tooltip.bar.nama_sekolah || '—'}</div>
          <div className="mt-1.5 flex items-center gap-2">
            <ClusterPill label={tooltip.bar.cluster_label} />
            <span className="font-mono font-bold text-gray-100">
              {fmtScore(tooltip.bar.silhouette_value)}
            </span>
          </div>
        </div>
      )}
    </div>
  )
}

// ─────────────────────── Main Page ──────────────────────────────

export default function EvaluationPage() {
  const { isAdmin } = useAuth()

  // Run picker
  const [runs, setRuns]                   = useState([])
  const [runsLoading, setRunsLoading]     = useState(true)
  const [runsError, setRunsError]         = useState(null)
  const [selectedRunId, setSelectedRunId] = useState(null)

  // Active evaluation (latest for selected run)
  const [evaluation, setEvaluation]   = useState(null)
  const [evalLoading, setEvalLoading] = useState(false)
  const pollRef                       = useRef(null)

  // Tab data
  const [activeTab, setActiveTab]       = useState('summary')
  const [summary, setSummary]           = useState(null)
  const [clusterStats, setClusterStats] = useState(null)
  const [plotData, setPlotData]         = useState(null)
  const [interp, setInterp]             = useState(null)

  // Detail table (server-side pagination + TanStack Table)
  const [samples, setSamples]               = useState(null)
  const [samplesTotal, setSamplesTotal]     = useState(0)
  const [samplesPage, setSamplesPage]       = useState(1)
  const [samplesSearch, setSamplesSearch]   = useState('')
  const [samplesCluster, setSamplesCluster] = useState('')
  const [samplesSortBy, setSamplesSortBy]   = useState('row_index')
  const [samplesSortDir, setSamplesSortDir] = useState('asc')
  const [sampleModal, setSampleModal]       = useState(null)

  // Actions
  const [calculating, setCalculating] = useState(false)
  const [calcError, setCalcError]     = useState(null)
  const [exporting, setExporting]     = useState(null)

  // History modal
  const [historyOpen, setHistoryOpen]       = useState(false)
  const [history, setHistory]               = useState([])
  const [historyLoading, setHistoryLoading] = useState(false)

  // ── Load available runs ──────────────────────────────────────
  const loadRuns = useCallback(async () => {
    setRunsLoading(true)
    setRunsError(null)
    try {
      const res = await evaluationService.listAvailableRuns()
      setRuns(res.data || [])
    } catch {
      setRunsError('Gagal memuat daftar clustering run.')
    } finally {
      setRunsLoading(false)
    }
  }, [])

  useEffect(() => { loadRuns() }, [loadRuns])

  // ── Load evaluation for selected run ────────────────────────
  const loadEvaluation = useCallback(async (runId) => {
    if (!runId) return
    setEvalLoading(true)
    try {
      const res = await evaluationService.getRunEvaluation(runId)
      setEvaluation(res.data)
    } catch (err) {
      if (err.response?.status === 404) {
        setEvaluation(null)
      }
    } finally {
      setEvalLoading(false)
    }
  }, [])

  // ── Poll while evaluation is running/pending ────────────────
  useEffect(() => {
    if (pollRef.current) {
      clearInterval(pollRef.current)
      pollRef.current = null
    }
    if (!selectedRunId || !evaluation) return
    if (evaluation.status === 'running' || evaluation.status === 'pending') {
      pollRef.current = setInterval(async () => {
        try {
          const res = await evaluationService.getRunEvaluation(selectedRunId)
          setEvaluation(res.data)
          if (res.data.status === 'completed' || res.data.status === 'failed') {
            clearInterval(pollRef.current)
            pollRef.current = null
            setSummary(null)
            setClusterStats(null)
            setPlotData(null)
            setInterp(null)
            setSamples(null)
            loadRuns()
          }
        } catch {
          // ignore transient poll errors
        }
      }, 1500)
    }
    return () => {
      if (pollRef.current) {
        clearInterval(pollRef.current)
        pollRef.current = null
      }
    }
  }, [evaluation?.status, evaluation?.id, selectedRunId, loadRuns])

  // ── Load tab data when evaluation is completed ───────────────
  useEffect(() => {
    if (!evaluation || evaluation.status !== 'completed') return
    const runId = evaluation.clustering_run_id
    if (activeTab === 'summary' && !summary) {
      evaluationService.getSummary(runId).then((r) => setSummary(r.data)).catch(() => {})
    }
    if (activeTab === 'statistics' && !clusterStats) {
      evaluationService.getClusterStats(runId).then((r) => setClusterStats(r.data)).catch(() => {})
    }
    if (activeTab === 'plot' && !plotData) {
      evaluationService.getSilhouettePlot(runId).then((r) => setPlotData(r.data)).catch(() => {})
    }
    if (activeTab === 'interpretation' && !interp) {
      evaluationService.getInterpretation(runId).then((r) => setInterp(r.data)).catch(() => {})
    }
  }, [activeTab, evaluation, summary, clusterStats, plotData, interp])

  // ── Load samples ─────────────────────────────────────────────
  const loadSamples = useCallback(async () => {
    if (!evaluation || evaluation.status !== 'completed') return
    try {
      const res = await evaluationService.getSamples(evaluation.clustering_run_id, {
        page: samplesPage,
        page_size: 50,
        search: samplesSearch || undefined,
        cluster_filter: samplesCluster || undefined,
        sort_by: samplesSortBy,
        sort_dir: samplesSortDir,
      })
      setSamples(res.data.items || [])
      setSamplesTotal(res.data.total || 0)
    } catch {
      setSamples([])
    }
  }, [evaluation, samplesPage, samplesSearch, samplesCluster, samplesSortBy, samplesSortDir])

  useEffect(() => {
    if (activeTab === 'detail') loadSamples()
  }, [activeTab, loadSamples])

  // ── Select run ───────────────────────────────────────────────
  const selectRun = useCallback((runId) => {
    setSelectedRunId(runId)
    setEvaluation(null)
    setSummary(null)
    setClusterStats(null)
    setPlotData(null)
    setInterp(null)
    setSamples(null)
    setSamplesPage(1)
    setSamplesSearch('')
    setSamplesCluster('')
    setActiveTab('summary')
    setCalcError(null)
    loadEvaluation(runId)
  }, [loadEvaluation])

  // ── Calculate ────────────────────────────────────────────────
  const handleCalculate = async () => {
    if (!selectedRunId) return
    setCalculating(true)
    setCalcError(null)
    try {
      await evaluationService.calculate(selectedRunId)
      setSummary(null)
      setClusterStats(null)
      setPlotData(null)
      setInterp(null)
      setSamples(null)
      await loadEvaluation(selectedRunId)
    } catch (err) {
      setCalcError(err.response?.data?.detail || 'Gagal memulai evaluasi.')
    } finally {
      setCalculating(false)
    }
  }

  // ── Export ───────────────────────────────────────────────────
  const handleExport = async (type) => {
    if (!evaluation) return
    setExporting(type)
    try {
      const fn   = type === 'excel' ? evaluationService.exportExcel : evaluationService.exportPdf
      const ext  = type === 'excel' ? 'xlsx' : 'pdf'
      const mime = type === 'excel'
        ? 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        : 'application/pdf'
      const res  = await fn(evaluation.id)
      downloadBlob(
        res.data,
        `evaluasi_silhouette_run${evaluation.clustering_run_id}_eval${evaluation.id}.${ext}`,
        mime,
      )
    } catch {
      setCalcError('Gagal mengekspor file evaluasi.')
    } finally {
      setExporting(null)
    }
  }

  // ── History ──────────────────────────────────────────────────
  const openHistory = async () => {
    setHistoryOpen(true)
    setHistoryLoading(true)
    try {
      const res = await evaluationService.getHistory()
      setHistory(res.data || [])
    } catch {
      setHistory([])
    } finally {
      setHistoryLoading(false)
    }
  }

  // ── Sort helper ──────────────────────────────────────────────
  const toggleSort = useCallback((col) => {
    if (samplesSortBy === col) {
      setSamplesSortDir((d) => (d === 'asc' ? 'desc' : 'asc'))
    } else {
      setSamplesSortBy(col)
      setSamplesSortDir('asc')
    }
    setSamplesPage(1)
  }, [samplesSortBy])

  const SortIcon = ({ col }) => {
    if (samplesSortBy !== col) return <ArrowUpDown className="h-3 w-3 opacity-50" />
    return samplesSortDir === 'asc'
      ? <ArrowUp className="h-3 w-3" />
      : <ArrowDown className="h-3 w-3" />
  }

  // ── TanStack Table columns for Detail Hasil ──────────────────
  const detailColumns = useMemo(() => [
    {
      accessorKey: 'no',
      header: 'No',
      cell: (info) => <span className="font-mono text-xs text-secondary">{info.getValue()}</span>,
    },
    {
      accessorKey: 'nama_guru',
      sortKey: 'nama_guru',
      header: 'Nama Guru SMA',
      cell: (info) => <span className="font-medium text-primary-dark">{info.getValue() || '—'}</span>,
    },
    {
      accessorKey: 'nama_sekolah',
      header: 'Nama Sekolah SMA',
      cell: (info) => <span className="text-xs text-secondary">{info.getValue() || '—'}</span>,
    },
    {
      accessorKey: 'cluster_label',
      sortKey: 'cluster_label',
      header: 'Cluster',
      cell: (info) => <ClusterPill label={info.getValue()} />,
    },
    {
      accessorKey: 'z_jam_mengajar',
      sortKey: 'z_jam_mengajar',
      header: 'Z Jam Mengajar',
      cell: (info) => (
        <span className="font-mono text-xs">
          {info.getValue() != null ? Number(info.getValue()).toFixed(4) : '—'}
        </span>
      ),
    },
    {
      accessorKey: 'z_jam_ekuivalen',
      sortKey: 'z_jam_ekuivalen',
      header: 'Z Jam Ekuivalen',
      cell: (info) => (
        <span className="font-mono text-xs">
          {info.getValue() != null ? Number(info.getValue()).toFixed(4) : '—'}
        </span>
      ),
    },
    {
      accessorKey: 'silhouette_value',
      sortKey: 'silhouette_value',
      header: 'Silhouette Score',
      cell: (info) => {
        const val = info.getValue()
        return (
          <span className={`font-mono font-bold text-xs ${silhouetteColorClass(val)}`}>
            {fmtScore(val)}
          </span>
        )
      },
    },
    {
      id: 'keterangan',
      header: 'Keterangan',
      cell: (info) => {
        const val = info.row.original.silhouette_value
        return (
          <span className={`text-xs font-medium ${silhouetteColorClass(val)}`}>
            {silhouetteKet(val)}
          </span>
        )
      },
    },
  ], [])

  const table = useReactTable({
    data: samples || [],
    columns: detailColumns,
    getCoreRowModel: getCoreRowModel(),
  })

  const selectedRun = runs.find((r) => r.run_id === selectedRunId) || null

  // ── Render: Run Picker ───────────────────────────────────────
  const renderRunPicker = () => (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold text-primary-dark">Evaluasi Silhouette Score</h1>
          <p className="text-sm text-secondary mt-1">
            Mengukur kualitas hasil pengelompokan K-Means Clustering berdasarkan kohesi dalam cluster
            dan pemisahan antarcluster. Pilih riwayat hasil clustering untuk dievaluasi.
          </p>
        </div>
        <div className="flex items-center gap-2">
          <Button variant="outline" size="sm" onClick={openHistory}>
            <Eye className="h-4 w-4" /> Riwayat Evaluasi
          </Button>
          <Button variant="outline" size="sm" onClick={loadRuns}>
            <RefreshCw className="h-4 w-4" /> Refresh
          </Button>
        </div>
      </div>

      <Alert type="info" title="Konfigurasi Evaluasi Penelitian">
        Evaluasi menggunakan fungsi <code>silhouette_score()</code> dan <code>silhouette_samples()</code> dari{' '}
        <strong>scikit-learn</strong> dengan metrik jarak <strong>Euclidean</strong> pada dua variabel standar:{' '}
        <code>z_jam_mengajar</code> dan <code>z_jam_ekuivalen</code> (3 cluster: C1, C2, C3).
      </Alert>

      {runsLoading ? (
        <div className="flex justify-center py-14"><Spinner size="lg" /></div>
      ) : runsError ? (
        <Alert type="error">{runsError}</Alert>
      ) : runs.length === 0 ? (
        <Card>
          <CardContent className="text-center py-12 space-y-3">
            <Layers className="h-10 w-10 text-border mx-auto" />
            <p className="text-sm font-medium text-primary-dark">
              Belum ada hasil clustering yang tersedia
            </p>
            <p className="text-xs text-secondary max-w-md mx-auto">
              {isAdmin
                ? 'Jalankan proses K-Means Clustering terlebih dahulu pada halaman Hasil Clustering.'
                : 'Belum ada hasil clustering yang dibagikan kepada akun Anda oleh Admin.'}
            </p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-3">
          {runs.map((run) => (
            <Card key={run.run_id} className="hover:border-primary/40 transition-colors">
              <CardContent className="p-5 flex flex-wrap items-center justify-between gap-4">
                <div className="min-w-0 flex-1 space-y-1.5">
                  <div className="flex items-center gap-2.5 flex-wrap">
                    <span className="font-bold text-base text-primary-dark">
                      {run.analysis_name || `Analisis #${run.analysis_id}`}
                    </span>
                    <Badge variant="default">Run #{run.run_id}</Badge>
                    {run.has_evaluation ? (
                      <Badge variant="success">Sudah Dievaluasi</Badge>
                    ) : (
                      <Badge variant="warning">Belum Dievaluasi</Badge>
                    )}
                  </div>
                  <div className="flex flex-wrap gap-x-5 gap-y-1 text-xs text-secondary">
                    <span>
                      Dataset: <strong className="text-primary-dark">{run.dataset_name || '—'}</strong>
                    </span>
                    <span>
                      Jumlah Data: <strong className="text-primary-dark">{run.total_data ?? '—'} guru</strong>
                    </span>
                    <span>
                      Tanggal Clustering: <strong className="text-primary-dark">{fmtDate(run.clustering_date)}</strong>
                    </span>
                    {run.has_evaluation && run.latest_evaluation_score != null && (
                      <span>
                        Silhouette Score:{' '}
                        <strong className="text-primary font-mono">
                          {fmtScore(run.latest_evaluation_score)}
                        </strong>
                      </span>
                    )}
                  </div>
                </div>

                <div className="flex items-center gap-2 flex-shrink-0">
                  {run.has_evaluation && (
                    <Button variant="outline" size="sm" onClick={() => selectRun(run.run_id)}>
                      <Eye className="h-3.5 w-3.5" /> Lihat Evaluasi
                    </Button>
                  )}
                  {isAdmin && (
                    <Button size="sm" onClick={() => selectRun(run.run_id)}>
                      {run.has_evaluation ? (
                        <><RefreshCw className="h-3.5 w-3.5" /> Evaluasi Ulang</>
                      ) : (
                        <><Play className="h-3.5 w-3.5" /> Jalankan Evaluasi</>
                      )}
                    </Button>
                  )}
                  {!isAdmin && !run.has_evaluation && (
                    <span className="text-xs text-secondary italic">Menunggu evaluasi Admin</span>
                  )}
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      )}
    </div>
  )

  // ── Render: Evaluation Header & Metadata Banner ──────────────
  const renderEvalHeader = () => (
    <div className="space-y-4 mb-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <Button
          variant="ghost"
          size="sm"
          onClick={() => {
            setSelectedRunId(null)
            setEvaluation(null)
          }}
        >
          <ChevronLeft className="h-4 w-4" /> Kembali ke Daftar
        </Button>
        <div className="flex items-center gap-2">
          <StatusBadge status={evaluation?.status} />
          <Button variant="outline" size="sm" onClick={openHistory}>
            <Eye className="h-3.5 w-3.5" /> Riwayat Evaluasi
          </Button>
        </div>
      </div>

      <div>
        <h1 className="text-2xl font-bold text-primary-dark">Evaluasi Silhouette Score</h1>
        <p className="text-sm text-secondary mt-1">
          Pengukuran kualitas pengelompokan K-Means Clustering (K=3) menggunakan metrik jarak Euclidean.
        </p>
      </div>

      <Card>
        <CardContent className="p-4">
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-4 text-xs">
            <div>
              <div className="text-secondary">Nama Analisis</div>
              <div className="font-semibold text-primary-dark mt-0.5 truncate">
                {summary?.analysis_name || selectedRun?.analysis_name || '—'}
              </div>
            </div>
            <div>
              <div className="text-secondary">Nama Dataset</div>
              <div className="font-semibold text-primary-dark mt-0.5 truncate">
                {summary?.dataset_name || selectedRun?.dataset_name || '—'}
              </div>
            </div>
            <div>
              <div className="text-secondary">Tanggal Clustering</div>
              <div className="font-semibold text-primary-dark mt-0.5">
                {fmtDate(selectedRun?.clustering_date)}
              </div>
            </div>
            <div>
              <div className="text-secondary">ID Clustering Run</div>
              <div className="font-semibold font-mono text-primary-dark mt-0.5">
                #{selectedRunId}
              </div>
            </div>
            <div>
              <div className="text-secondary">Jumlah Data</div>
              <div className="font-semibold text-primary-dark mt-0.5">
                {evaluation?.n_evaluated ?? selectedRun?.total_data ?? '—'} guru
              </div>
            </div>
            <div>
              <div className="text-secondary">Jumlah Cluster</div>
              <div className="font-semibold text-primary-dark mt-0.5">
                {evaluation?.n_clusters ?? 3} (C1, C2, C3)
              </div>
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  )

  // ── Render: No Evaluation State ──────────────────────────────
  const renderNoEvaluation = () => (
    <div>
      {renderEvalHeader()}
      <Card>
        <CardContent className="text-center py-12 space-y-4">
          <Award className="h-12 w-12 text-border mx-auto" />
          <div>
            <h3 className="text-base font-semibold text-primary-dark">Belum Ada Evaluasi</h3>
            <p className="text-sm text-secondary mt-1 max-w-md mx-auto">
              Hasil clustering Run #{selectedRunId} belum pernah dievaluasi menggunakan Silhouette Score.
            </p>
          </div>
          {calcError && <Alert type="error">{calcError}</Alert>}
          {isAdmin ? (
            <Button onClick={handleCalculate} loading={calculating}>
              <Play className="h-4 w-4" /> Jalankan Evaluasi Silhouette Score
            </Button>
          ) : (
            <Alert type="info">
              Hanya Admin yang dapat menjalankan evaluasi. Silakan tunggu hingga Admin menjalankan evaluasi.
            </Alert>
          )}
        </CardContent>
      </Card>
    </div>
  )

  // ── Render: Evaluation Running ───────────────────────────────
  const renderRunning = () => (
    <div>
      {renderEvalHeader()}
      <Card>
        <CardContent className="text-center py-14 space-y-3">
          <Loader2 className="h-10 w-10 animate-spin text-primary mx-auto" />
          <div className="text-base font-semibold text-primary-dark">
            Evaluasi Silhouette Score sedang diproses…
          </div>
          <p className="text-xs text-secondary">
            Halaman akan diperbarui secara otomatis setelah perhitungan selesai.
          </p>
        </CardContent>
      </Card>
    </div>
  )

  // ── Render: Evaluation Failed ────────────────────────────────
  const renderFailed = () => (
    <div className="space-y-4">
      {renderEvalHeader()}
      <Alert type="error" title="Evaluasi Gagal">
        {evaluation?.error_message || 'Terjadi kesalahan saat menghitung Silhouette Score.'}
      </Alert>
      {calcError && <Alert type="error">{calcError}</Alert>}
      {isAdmin && (
        <Button onClick={handleCalculate} loading={calculating}>
          <RefreshCw className="h-4 w-4" /> Jalankan Ulang Evaluasi
        </Button>
      )}
    </div>
  )

  // ── Tab: Ringkasan ───────────────────────────────────────────
  const renderSummary = () => {
    if (!summary) return <div className="flex justify-center py-10"><Spinner /></div>

    const score = summary.score_overall
    let quality = 'Rendah'
    let qColor  = 'text-red-600'
    if (score >= 0.71)      { quality = 'Sangat Baik'; qColor = 'text-emerald-600' }
    else if (score >= 0.51) { quality = 'Baik';        qColor = 'text-blue-600' }
    else if (score >= 0.26) { quality = 'Cukup';       qColor = 'text-amber-600' }

    const cards = [
      { label: 'Silhouette Score', value: fmtScore(score), sub: quality, cls: qColor, icon: Award },
      { label: 'Jumlah Data', value: summary.n_evaluated ?? '—', sub: 'Guru dievaluasi', cls: 'text-primary', icon: Users },
      { label: 'Nilai Minimum', value: fmtScore(summary.score_min), sub: 'Silhouette terendah', cls: 'text-gray-700', icon: TrendingUp },
      { label: 'Nilai Maksimum', value: fmtScore(summary.score_max), sub: 'Silhouette tertinggi', cls: 'text-emerald-600', icon: TrendingUp },
      { label: 'Nilai Negatif', value: summary.n_negative ?? 0, sub: 'Indikasi kurang sesuai', cls: 'text-red-600', icon: AlertTriangle },
    ]

    return (
      <div className="space-y-6">
        <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
          {cards.map((c) => {
            const Icon = c.icon
            return (
              <Card key={c.label}>
                <CardContent className="p-4">
                  <div className="flex items-center justify-between mb-1.5">
                    <span className="text-xs font-medium text-secondary">{c.label}</span>
                    <Icon className={`h-4 w-4 ${c.cls}`} />
                  </div>
                  <div className={`text-2xl font-bold font-mono ${c.cls}`}>{c.value}</div>
                  <div className="text-[11px] text-secondary mt-1">{c.sub}</div>
                </CardContent>
              </Card>
            )
          })}
        </div>

        <Card>
          <CardHeader>
            <h3 className="text-sm font-semibold text-primary-dark">Informasi Teknis Evaluasi</h3>
          </CardHeader>
          <CardContent className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4 text-xs">
            {[
              ['ID Evaluasi', `#${evaluation?.id}`],
              ['ID Clustering Run', `#${evaluation?.clustering_run_id}`],
              ['Variabel Input', 'z_jam_mengajar, z_jam_ekuivalen'],
              ['Metrik Jarak', summary.metric || 'euclidean'],
              ['Jumlah Cluster', `${summary.n_clusters || 3} (C1, C2, C3)`],
              ['Tanggal Selesai', fmtDate(summary.completed_at)],
              ['Kualitas Struktur', quality],
              ['Status Evaluasi', evaluation?.status],
            ].map(([k, v]) => (
              <div key={k}>
                <div className="text-secondary">{k}</div>
                <div className="font-semibold text-primary-dark mt-0.5">{String(v ?? '—')}</div>
              </div>
            ))}
          </CardContent>
        </Card>

        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {(summary.cluster_statistics || []).map((cs) => (
            <Card key={cs.cluster_label} style={{ borderLeft: `4px solid ${CLUSTER_COLORS[cs.cluster_label]}` }}>
              <CardContent className="p-5 space-y-3">
                <div className="flex items-center justify-between">
                  <ClusterPill label={cs.cluster_label} />
                  <span className="text-xs font-medium text-secondary">{cs.member_count} anggota</span>
                </div>
                <div className="grid grid-cols-3 gap-2 text-xs pt-1 border-t border-border/60">
                  <div>
                    <div className="text-secondary">Rata-rata</div>
                    <div className="font-mono font-bold text-primary-dark mt-0.5">{fmtScore(cs.score_mean)}</div>
                  </div>
                  <div>
                    <div className="text-secondary">Minimum</div>
                    <div className="font-mono font-bold text-red-600 mt-0.5">{fmtScore(cs.score_min)}</div>
                  </div>
                  <div>
                    <div className="text-secondary">Maksimum</div>
                    <div className="font-mono font-bold text-emerald-600 mt-0.5">{fmtScore(cs.score_max)}</div>
                  </div>
                </div>
              </CardContent>
            </Card>
          ))}
        </div>
      </div>
    )
  }

  // ── Tab: Silhouette Plot ─────────────────────────────────────
  const renderPlot = () => {
    if (!plotData) return <div className="flex justify-center py-10"><Spinner /></div>
    return (
      <div className="space-y-4">
        <Card>
          <CardHeader>
            <div>
              <h3 className="text-sm font-semibold text-primary-dark">Silhouette Plot per Anggota Cluster</h3>
              <p className="text-xs text-secondary mt-0.5">
                Setiap batang horizontal menunjukkan nilai Silhouette satu guru, diurutkan naik dalam masing-masing cluster.
              </p>
            </div>
          </CardHeader>
          <CardContent className="space-y-4">
            <div className="flex flex-wrap items-center gap-4 text-xs">
              {Object.entries(CLUSTER_COLORS).map(([lbl, color]) => (
                <div key={lbl} className="flex items-center gap-1.5">
                  <span className="h-3 w-3 rounded-sm inline-block" style={{ backgroundColor: color }} />
                  <span className="font-medium text-primary-dark">
                    Cluster {lbl} ({(plotData.groups?.[lbl] || []).length} data)
                  </span>
                </div>
              ))}
              <div className="flex items-center gap-1.5">
                <span className="h-3 w-3 rounded-sm inline-block bg-red-500" />
                <span className="text-secondary">Nilai Negatif (&lt; 0)</span>
              </div>
              <div className="flex items-center gap-1.5">
                <span className="w-5 border-t-2 border-dashed border-primary-dark inline-block" />
                <span className="text-secondary">
                  Rata-rata Keseluruhan ({fmtScore(plotData.overall_score)})
                </span>
              </div>
            </div>

            <div className="max-h-[520px] overflow-y-auto overflow-x-auto border border-border rounded-lg p-2 bg-surface/30">
              <SilhouettePlot plotData={plotData} />
            </div>
          </CardContent>
        </Card>

        <Alert type="info">
          Arahkan kursor ke batang pada grafik untuk melihat nama guru, asal sekolah, cluster, dan nilai Silhouette individu.
        </Alert>
      </div>
    )
  }

  // ── Tab: Statistik Cluster ───────────────────────────────────
  const renderStatistics = () => {
    if (!clusterStats) return <div className="flex justify-center py-10"><Spinner /></div>

    const chartData = clusterStats.map((s) => ({
      name: s.cluster_label,
      'Rata-rata': Number((s.score_mean || 0).toFixed(4)),
      Minimum: Number((s.score_min || 0).toFixed(4)),
      Maksimum: Number((s.score_max || 0).toFixed(4)),
    }))

    return (
      <div className="space-y-6">
        <Card>
          <CardHeader>
            <h3 className="text-sm font-semibold text-primary-dark">
              Perbandingan Rata-Rata Silhouette Score per Cluster
            </h3>
          </CardHeader>
          <CardContent>
            <div className="h-72">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={chartData} margin={{ top: 10, right: 24, left: 0, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#E5E7EB" />
                  <XAxis dataKey="name" tick={{ fill: '#6B7280', fontSize: 13 }} />
                  <YAxis domain={[-1, 1]} tick={{ fill: '#6B7280', fontSize: 11 }} />
                  <RechartsTooltip
                    contentStyle={{ backgroundColor: '#1F2937', border: 'none', borderRadius: 8, color: '#fff', fontSize: 12 }}
                    labelStyle={{ color: '#D1FAE5' }}
                  />
                  <ReferenceLine y={0} stroke="#9CA3AF" strokeDasharray="4 2" />
                  <Bar dataKey="Rata-rata" radius={[6, 6, 0, 0]}>
                    {chartData.map((entry) => (
                      <Cell key={entry.name} fill={CLUSTER_COLORS[entry.name]} />
                    ))}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <h3 className="text-sm font-semibold text-primary-dark">Tabel Statistik Silhouette per Cluster</h3>
          </CardHeader>
          <CardContent className="p-0">
            <Table>
              <thead>
                <tr>
                  <Th>Cluster</Th>
                  <Th>Jumlah Anggota</Th>
                  <Th>Rata-rata Silhouette</Th>
                  <Th>Nilai Minimum</Th>
                  <Th>Nilai Maksimum</Th>
                </tr>
              </thead>
              <tbody>
                {clusterStats.map((s) => (
                  <tr key={s.cluster_label}>
                    <Td><ClusterPill label={s.cluster_label} /></Td>
                    <Td className="font-medium">{s.member_count}</Td>
                    <Td className="font-mono font-bold text-primary">{fmtScore(s.score_mean)}</Td>
                    <Td className={`font-mono ${s.score_min < 0 ? 'text-red-600' : 'text-secondary'}`}>
                      {fmtScore(s.score_min)}
                    </Td>
                    <Td className="font-mono text-emerald-600">{fmtScore(s.score_max)}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </CardContent>
        </Card>
      </div>
    )
  }

  // ── Tab: Detail Hasil ────────────────────────────────────────
  const renderDetail = () => {
    const totalPages = Math.max(1, Math.ceil(samplesTotal / 50))
    return (
      <div className="space-y-4">
        <div className="flex flex-wrap items-center gap-3">
          <div className="relative flex-1 min-w-[220px]">
            <Search className="h-4 w-4 absolute left-3 top-1/2 -translate-y-1/2 text-secondary" />
            <input
              value={samplesSearch}
              onChange={(e) => { setSamplesSearch(e.target.value); setSamplesPage(1) }}
              placeholder="Cari nama guru atau sekolah…"
              className="h-9 w-full rounded-lg border border-border bg-white pl-9 pr-3 text-sm text-primary-dark focus:outline-none focus:ring-2 focus:ring-primary/30"
            />
          </div>
          <select
            value={samplesCluster}
            onChange={(e) => { setSamplesCluster(e.target.value); setSamplesPage(1) }}
            className="h-9 rounded-lg border border-border bg-white px-3 text-sm text-primary-dark focus:outline-none focus:ring-2 focus:ring-primary/30"
          >
            <option value="">Semua Cluster</option>
            <option value="C1">Cluster C1</option>
            <option value="C2">Cluster C2</option>
            <option value="C3">Cluster C3</option>
          </select>
          <span className="text-xs font-medium text-secondary">
            Menampilkan {samples?.length ?? 0} dari {samplesTotal} data
          </span>
        </div>

        <Card>
          <CardContent className="p-0">
            {!samples ? (
              <div className="flex justify-center py-12"><Spinner /></div>
            ) : (
              <div className="max-h-[500px] overflow-y-auto rounded-lg">
                <table className="w-full text-sm border-collapse">
                  <thead className="sticky top-0 z-10 bg-surface shadow-sm">
                    {table.getHeaderGroups().map((hg) => (
                      <tr key={hg.id}>
                        {hg.headers.map((header) => {
                          const sortKey = header.column.columnDef.sortKey
                          return (
                            <th
                              key={header.id}
                              className="px-4 py-3 text-left text-xs font-semibold uppercase tracking-wide text-secondary bg-surface border-b border-border whitespace-nowrap"
                            >
                              {sortKey ? (
                                <button
                                  type="button"
                                  onClick={() => toggleSort(sortKey)}
                                  className="inline-flex items-center gap-1 hover:text-primary-dark cursor-pointer"
                                >
                                  {flexRender(header.column.columnDef.header, header.getContext())}
                                  <SortIcon col={sortKey} />
                                </button>
                              ) : (
                                flexRender(header.column.columnDef.header, header.getContext())
                              )}
                            </th>
                          )
                        })}
                      </tr>
                    ))}
                  </thead>
                  <tbody>
                    {table.getRowModel().rows.length === 0 ? (
                      <tr>
                        <td colSpan={detailColumns.length} className="text-center py-10 text-secondary">
                          Tidak ada data yang sesuai filter.
                        </td>
                      </tr>
                    ) : (
                      table.getRowModel().rows.map((row) => (
                        <tr
                          key={row.id}
                          onClick={() => setSampleModal(row.original)}
                          className="cursor-pointer hover:bg-surface/60 transition-colors"
                        >
                          {row.getVisibleCells().map((cell) => (
                            <Td key={cell.id}>
                              {flexRender(cell.column.columnDef.cell, cell.getContext())}
                            </Td>
                          ))}
                        </tr>
                      ))
                    )}
                  </tbody>
                </table>
              </div>
            )}
          </CardContent>
        </Card>

        {totalPages > 1 && (
          <div className="flex items-center justify-center gap-3 pt-1">
            <Button
              variant="outline"
              size="sm"
              disabled={samplesPage <= 1}
              onClick={() => setSamplesPage((p) => p - 1)}
            >
              <ChevronLeft className="h-4 w-4" />
            </Button>
            <span className="text-xs text-secondary">
              Halaman {samplesPage} dari {totalPages}
            </span>
            <Button
              variant="outline"
              size="sm"
              disabled={samplesPage >= totalPages}
              onClick={() => setSamplesPage((p) => p + 1)}
            >
              <ChevronRight className="h-4 w-4" />
            </Button>
          </div>
        )}

        <Modal open={!!sampleModal} onClose={() => setSampleModal(null)} title="Detail Silhouette Guru">
          {sampleModal && (
            <div className="space-y-3 text-sm">
              {[
                ['Nomor Urut', sampleModal.no],
                ['Nama Guru SMA', sampleModal.nama_guru || '—'],
                ['Nama Sekolah SMA', sampleModal.nama_sekolah || '—'],
                ['Cluster', <ClusterPill key="c" label={sampleModal.cluster_label} />],
                ['Z Jam Mengajar', sampleModal.z_jam_mengajar?.toFixed(6) ?? '—'],
                ['Z Jam Ekuivalen', sampleModal.z_jam_ekuivalen?.toFixed(6) ?? '—'],
                [
                  'Silhouette Score',
                  <span key="s" className={`font-mono font-bold ${silhouetteColorClass(sampleModal.silhouette_value)}`}>
                    {fmtScore(sampleModal.silhouette_value, 6)}
                  </span>,
                ],
                [
                  'Keterangan',
                  <span key="k" className={`font-medium ${silhouetteColorClass(sampleModal.silhouette_value)}`}>
                    {silhouetteKet(sampleModal.silhouette_value)}
                  </span>,
                ],
              ].map(([k, v]) => (
                <div key={k} className="flex items-center justify-between gap-4 border-b border-border/50 pb-2">
                  <span className="text-secondary">{k}</span>
                  <span className="font-medium text-primary-dark text-right">{v}</span>
                </div>
              ))}
            </div>
          )}
        </Modal>
      </div>
    )
  }

  // ── Tab: Interpretasi ────────────────────────────────────────
  const renderInterpretation = () => {
    if (!interp) return <div className="flex justify-center py-10"><Spinner /></div>

    const sections = [
      { title: 'Kualitas Clustering Keseluruhan', content: interp.overall_detail, icon: Award, cls: 'text-primary' },
      { title: 'Analisis Data Bernilai Negatif', content: interp.negative_text, icon: AlertTriangle, cls: 'text-amber-600' },
      { title: 'Perbandingan Antar Cluster', content: interp.cluster_comparison, icon: Layers, cls: 'text-secondary' },
      { title: 'Metodologi Evaluasi', content: interp.method_text, icon: Info, cls: 'text-gray-600' },
    ]

    return (
      <div className="space-y-4">
        <Card className="border-primary/30 bg-primary/5">
          <CardContent className="p-5 flex items-center gap-4">
            <Award className="h-10 w-10 text-primary flex-shrink-0" />
            <div>
              <div className="text-xs font-semibold text-primary uppercase tracking-wide">
                Kualitas Pengelompokan
              </div>
              <div className="text-2xl font-bold text-primary-dark">{interp.overall_quality}</div>
              <div className="text-xs text-secondary mt-1">
                Silhouette Score: <strong className="font-mono text-primary-dark">{fmtScore(interp.score_overall)}</strong>
                {' · '}
                {interp.n_negative ?? 0} data bernilai negatif ({interp.pct_negative ?? 0}%) dari {interp.n_evaluated ?? 0} guru
              </div>
            </div>
          </CardContent>
        </Card>

        {sections.map((s) => {
          const Icon = s.icon
          return (
            <Card key={s.title}>
              <CardHeader>
                <div className="flex items-center gap-2">
                  <Icon className={`h-4 w-4 ${s.cls}`} />
                  <h3 className="text-sm font-semibold text-primary-dark">{s.title}</h3>
                </div>
              </CardHeader>
              <CardContent>
                <p className="text-sm text-primary-dark leading-relaxed whitespace-pre-line">
                  {s.content}
                </p>
              </CardContent>
            </Card>
          )
        })}
      </div>
    )
  }

  // ── Tab: Ekspor ──────────────────────────────────────────────
  const renderExport = () => (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <h3 className="text-sm font-semibold text-primary-dark">Ekspor Laporan Evaluasi Silhouette Score</h3>
        </CardHeader>
        <CardContent className="space-y-5">
          <p className="text-sm text-secondary">
            Unduh hasil evaluasi Silhouette Score untuk Clustering Run #{evaluation?.clustering_run_id} (Evaluasi #{evaluation?.id}).
          </p>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            <Card className="bg-emerald-50/60 border-emerald-200">
              <CardContent className="p-5 space-y-3">
                <div className="flex items-center gap-2.5 text-emerald-800 font-bold">
                  <FileSpreadsheet className="h-5 w-5" /> Excel (.xlsx)
                </div>
                <p className="text-xs text-secondary">
                  Berisi 5 sheet: Ringkasan Evaluasi, Rata-Rata Cluster, Hasil Silhouette per Guru,
                  Distribusi Cluster, dan Konfigurasi Evaluasi.
                </p>
                <Button
                  onClick={() => handleExport('excel')}
                  loading={exporting === 'excel'}
                >
                  <Download className="h-4 w-4" /> Unduh Excel (.xlsx)
                </Button>
              </CardContent>
            </Card>

            <Card className="bg-amber-50/60 border-amber-200">
              <CardContent className="p-5 space-y-3">
                <div className="flex items-center gap-2.5 text-amber-900 font-bold">
                  <FileText className="h-5 w-5" /> PDF (.pdf)
                </div>
                <p className="text-xs text-secondary">
                  Laporan ringkas hasil evaluasi Silhouette Score keseluruhan, statistik per cluster,
                  dan konfigurasi penelitian.
                </p>
                <Button
                  variant="outline"
                  onClick={() => handleExport('pdf')}
                  loading={exporting === 'pdf'}
                >
                  <Download className="h-4 w-4" /> Unduh PDF (.pdf)
                </Button>
              </CardContent>
            </Card>
          </div>
        </CardContent>
      </Card>
    </div>
  )

  // ── Render: Tabs + Content ───────────────────────────────────
  const renderTabs = () => (
    <div>
      {renderEvalHeader()}

      {calcError && (
        <div className="mb-4">
          <Alert type="error" onClose={() => setCalcError(null)}>{calcError}</Alert>
        </div>
      )}

      {isAdmin && evaluation?.status === 'completed' && (
        <div className="mb-4 flex justify-end">
          <Button size="sm" variant="outline" onClick={handleCalculate} loading={calculating}>
            <RefreshCw className="h-3.5 w-3.5" /> Jalankan Ulang Evaluasi
          </Button>
        </div>
      )}

      <div className="flex gap-1 overflow-x-auto border-b border-border mb-6">
        {TABS.map((tab) => {
          const Icon = tab.icon
          const active = activeTab === tab.id
          return (
            <button
              key={tab.id}
              type="button"
              onClick={() => setActiveTab(tab.id)}
              className={`flex items-center gap-1.5 px-4 py-2.5 text-xs font-semibold whitespace-nowrap border-b-2 transition-colors cursor-pointer ${
                active
                  ? 'border-primary text-primary-dark'
                  : 'border-transparent text-secondary hover:text-primary-dark'
              }`}
            >
              <Icon className="h-3.5 w-3.5" /> {tab.label}
            </button>
          )
        })}
      </div>

      <div>
        {activeTab === 'summary'        && renderSummary()}
        {activeTab === 'plot'           && renderPlot()}
        {activeTab === 'statistics'     && renderStatistics()}
        {activeTab === 'detail'         && renderDetail()}
        {activeTab === 'interpretation' && renderInterpretation()}
        {activeTab === 'export'         && renderExport()}
      </div>
    </div>
  )

  // ── History Modal ────────────────────────────────────────────
  const renderHistoryModal = () => (
    <Modal open={historyOpen} onClose={() => setHistoryOpen(false)} title="Riwayat Evaluasi Silhouette Score" maxWidth="max-w-2xl">
      {historyLoading ? (
        <div className="flex justify-center py-8"><Spinner /></div>
      ) : history.length === 0 ? (
        <p className="text-center py-8 text-sm text-secondary">Belum ada riwayat evaluasi.</p>
      ) : (
        <div className="space-y-2.5 max-h-[65vh] overflow-y-auto pr-1">
          {history.map((ev) => (
            <div
              key={ev.id}
              className="rounded-lg border border-border p-3.5 flex flex-wrap items-center justify-between gap-3"
            >
              <div className="min-w-0">
                <div className="font-semibold text-sm text-primary-dark">
                  {ev.analysis_name || `Run #${ev.clustering_run_id}`}
                  <span className="ml-2 font-normal text-xs text-secondary">Evaluasi #{ev.id}</span>
                </div>
                <div className="text-xs text-secondary flex flex-wrap gap-x-4 gap-y-1 mt-1">
                  <span>{ev.dataset_name || '—'}</span>
                  <span>{fmtDate(ev.created_at)}</span>
                  {ev.score_overall != null && (
                    <span className="font-mono font-semibold text-primary">
                      Score: {fmtScore(ev.score_overall)}
                    </span>
                  )}
                </div>
              </div>
              <div className="flex items-center gap-2">
                <StatusBadge status={ev.status} />
                {ev.status === 'completed' && (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      setHistoryOpen(false)
                      selectRun(ev.clustering_run_id)
                    }}
                  >
                    Lihat
                  </Button>
                )}
              </div>
            </div>
          ))}
        </div>
      )}
    </Modal>
  )

  // ── Main render ──────────────────────────────────────────────
  const needsLoader = evalLoading && selectedRunId !== null
  const hasRun      = selectedRunId !== null

  return (
    <div className="max-w-6xl mx-auto">
      {!hasRun && renderRunPicker()}

      {hasRun && needsLoader && (
        <div className="flex justify-center py-16"><Spinner size="lg" /></div>
      )}

      {hasRun && !needsLoader && !evaluation && renderNoEvaluation()}

      {hasRun && !needsLoader && evaluation && (
        evaluation.status === 'running' || evaluation.status === 'pending'
          ? renderRunning()
          : evaluation.status === 'failed'
          ? renderFailed()
          : renderTabs()
      )}

      {renderHistoryModal()}
    </div>
  )
}
