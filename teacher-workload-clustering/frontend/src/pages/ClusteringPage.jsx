/**
 * K-Means Clustering Page (K=3 fixed: C1, C2, C3).
 * Admin can run clustering on completed preprocessing analyses and manage user access.
 * Regular users can view clustering results for analyses granted to them.
 */
import React, { useState, useEffect, useCallback, useRef, useMemo } from 'react'
import {
  ScatterChart, Scatter, XAxis, YAxis, CartesianGrid, Tooltip, Legend,
  ResponsiveContainer, PieChart, Pie, Cell, BarChart, Bar, LineChart, Line,
  LabelList,
} from 'recharts'
import {
  useReactTable,
  getCoreRowModel,
  flexRender,
} from '@tanstack/react-table'
import {
  Play, RefreshCw, Download, Users, ArrowLeft, CheckCircle2,
  Clock, AlertCircle, Loader2, Search, ArrowUpDown, ArrowUp,
  ArrowDown, BarChart3, Layers, Target, GitCommitHorizontal,
  Table as TableIcon, Info, FileSpreadsheet, FileText,
} from 'lucide-react'
import {
  Button, Card, CardHeader, CardContent, Badge, Alert, Spinner, Modal,
  Input, Table, Th, Td,
} from '../components/ui'
import clusteringService from '../services/clusteringService'
import api from '../services/api'
import { useAuth } from '../hooks/useAuth'

// ─── Constants ────────────────────────────────────────────────────────────────
const CLUSTER_COLORS = { C1: '#406D5A', C2: '#F7DA88', C3: '#84B39A' }
const CLUSTER_TEXT   = { C1: '#FFFFFF', C2: '#24342E', C3: '#24342E' }

const TABS = [
  { id: 'ringkasan',   label: 'Ringkasan' },
  { id: 'visualisasi', label: 'Visualisasi Cluster' },
  { id: 'iterasi',     label: 'Iterasi Centroid' },
  { id: 'inertia',     label: 'Perbandingan Inertia' },
  { id: 'statistik',   label: 'Statistik Cluster' },
  { id: 'tabel',       label: 'Tabel Hasil' },
]

// ─── Helpers ──────────────────────────────────────────────────────────────────
function downloadBlob(data, filename, mime) {
  const url = URL.createObjectURL(new Blob([data], { type: mime }))
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  document.body.appendChild(a)
  a.click()
  a.remove()
  URL.revokeObjectURL(url)
}

function StatusBadge({ status }) {
  const map = {
    pending:   { variant: 'default', label: 'Menunggu' },
    running:   { variant: 'info',    label: 'Berjalan' },
    completed: { variant: 'success', label: 'Selesai' },
    failed:    { variant: 'danger',  label: 'Gagal' },
  }
  const meta = map[status] || { variant: 'default', label: status }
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

function formatDate(iso) {
  if (!iso) return '—'
  try {
    return new Date(iso).toLocaleDateString('id-ID', {
      day: '2-digit',
      month: 'short',
      year: 'numeric',
    })
  } catch {
    return iso
  }
}

// ─── Analysis & Run Picker ────────────────────────────────────────────────────
function AnalysisPicker({ analyses, runs, isAdmin, onSelect, onRun, loading, runningAnalysisId }) {
  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <div>
            <h3 className="text-base font-semibold text-primary-dark">
              Analisis Preprocessing Tersedia
            </h3>
            <p className="text-xs text-secondary mt-1">
              Hanya analisis preprocessing berstatus selesai (memiliki kolom{' '}
              <code>z_jam_mengajar</code> dan <code>z_jam_ekuivalen</code>) yang dapat dipilih.
            </p>
          </div>
        </CardHeader>
        <CardContent>
          {loading ? (
            <div className="flex justify-center py-8"><Spinner /></div>
          ) : analyses.length === 0 ? (
            <Alert type="info">
              {isAdmin
                ? 'Belum ada analisis preprocessing yang selesai. Jalankan seluruh 7 tahapan pada menu Preprocessing terlebih dahulu.'
                : 'Belum ada hasil analisis yang dibagikan kepada akun Anda.'}
            </Alert>
          ) : (
            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
              {analyses.map((a) => (
                <div
                  key={a.id}
                  className="border border-border rounded-xl p-4 hover:border-primary transition-colors flex flex-col justify-between bg-white"
                >
                  <div>
                    <div className="flex items-start justify-between gap-2 mb-2">
                      <h4 className="font-semibold text-primary-dark text-sm truncate" title={a.name}>
                        {a.name}
                      </h4>
                      <Badge variant="success">Selesai</Badge>
                    </div>
                    <p className="text-xs text-secondary truncate mb-1" title={a.dataset_name}>
                      Dataset: <span className="text-primary-dark font-medium">{a.dataset_name || '—'}</span>
                    </p>
                    <p className="text-xs text-secondary mb-2">
                      Tanggal: {formatDate(a.completed_at || a.created_at)} ·{' '}
                      <strong className="text-primary-dark">{a.total_rows != null ? `${a.total_rows} data akhir` : '—'}</strong>
                    </p>
                    <div className="mb-3">
                      <span className="inline-flex items-center gap-1 text-[11px] px-2 py-0.5 rounded bg-surface text-primary border border-border">
                        <CheckCircle2 className="h-3 w-3" />
                        {a.has_z_columns ? 'Siap clustering (Z-Score tersedia)' : 'Kolom Z-Score diperiksa'}
                      </span>
                    </div>
                  </div>
                  <div className="flex gap-2 pt-2 border-t border-border/60">
                    {a.has_clustering && a.clustering_run_id && (
                      <Button
                        size="sm"
                        variant="outline"
                        onClick={() => onSelect(a.clustering_run_id)}
                        className="flex-1 text-xs"
                      >
                        Lihat Hasil
                      </Button>
                    )}
                    {isAdmin && (
                      <Button
                        size="sm"
                        onClick={() => onRun(a.id)}
                        loading={runningAnalysisId === a.id}
                        disabled={!a.has_z_columns}
                        className="flex-1 text-xs"
                      >
                        <Play className="h-3.5 w-3.5" />
                        {a.has_clustering ? 'Jalankan Baru' : 'Jalankan Clustering'}
                      </Button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </CardContent>
      </Card>

      {/* Run History */}
      {runs.length > 0 && (
        <Card>
          <CardHeader>
            <h3 className="text-base font-semibold text-primary-dark">Riwayat Eksekusi Clustering</h3>
          </CardHeader>
          <CardContent>
            <Table>
              <thead>
                <tr>
                  <Th>Run</Th>
                  <Th>Analisis</Th>
                  <Th>Dataset</Th>
                  <Th>Status</Th>
                  <Th>Total Data</Th>
                  <Th>Inertia Terbaik</Th>
                  <Th>Iterasi</Th>
                  <Th>Tanggal</Th>
                  <Th>Aksi</Th>
                </tr>
              </thead>
              <tbody>
                {runs.map((r) => (
                  <tr key={r.id} className="hover:bg-surface/60">
                    <Td className="font-mono text-xs">#{r.id}</Td>
                    <Td className="font-medium">{r.analysis_name || `#${r.analysis_id}`}</Td>
                    <Td className="text-xs text-secondary">{r.dataset_name || '—'}</Td>
                    <Td><StatusBadge status={r.status} /></Td>
                    <Td>{r.total_data ?? '—'}</Td>
                    <Td className="font-mono text-xs">
                      {r.best_inertia != null ? r.best_inertia.toFixed(4) : '—'}
                    </Td>
                    <Td>{r.n_iterations ?? '—'}</Td>
                    <Td className="text-xs text-secondary">{formatDate(r.created_at)}</Td>
                    <Td>
                      {r.status === 'completed' ? (
                        <Button size="sm" variant="outline" onClick={() => onSelect(r.id)}>
                          Lihat Hasil
                        </Button>
                      ) : (
                        <span className="text-xs text-secondary">—</span>
                      )}
                    </Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </CardContent>
        </Card>
      )}
    </div>
  )
}

// ─── Tab 1: Ringkasan ─────────────────────────────────────────────────────────
function TabRingkasan({ summary }) {
  if (!summary) return <div className="flex justify-center py-16"><Spinner /></div>

  const stats = summary.cluster_stats || {}
  const centroids = summary.centroids || {}

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {[
          { label: 'Total Guru', value: summary.total_data ?? '—', icon: Users },
          { label: 'Jumlah Cluster (K)', value: summary.n_clusters ?? 3, icon: Target },
          {
            label: 'Inertia Terbaik',
            value: summary.best_inertia != null ? summary.best_inertia.toFixed(4) : '—',
            icon: BarChart3,
          },
          { label: 'Jumlah Iterasi', value: summary.n_iterations ?? '—', icon: GitCommitHorizontal },
        ].map((item) => {
          const Icon = item.icon
          return (
            <Card key={item.label}>
              <CardContent className="p-4">
                <div className="flex items-center justify-between mb-2">
                  <span className="text-xs text-secondary">{item.label}</span>
                  <Icon className="h-4 w-4 text-primary" />
                </div>
                <div className="text-2xl font-bold text-primary-dark">{item.value}</div>
              </CardContent>
            </Card>
          )
        })}
      </div>

      {/* Fixed Algorithm Parameters */}
      <Card>
        <CardHeader>
          <h3 className="text-sm font-semibold text-primary-dark">Konfigurasi Algoritma K-Means</h3>
        </CardHeader>
        <CardContent>
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 text-sm">
            {[
              ['Jumlah Cluster (K)', summary.n_clusters ?? 3],
              ['Metode Inisialisasi', summary.init_method ?? 'k-means++'],
              ['Random State', summary.random_state_base ?? 42],
              ['Jumlah Inisialisasi', summary.n_init_trials ?? 10],
              ['Maksimum Iterasi', summary.max_iter ?? 300],
              ['Toleransi', summary.tol ?? 0.0001],
              ['Percobaan Terbaik', `Percobaan #${summary.best_trial ?? '—'}`],
              ['Seed Terbaik', summary.best_seed ?? '—'],
            ].map(([k, v]) => (
              <div key={k} className="bg-surface rounded-lg p-3 border border-border/60">
                <div className="text-xs text-secondary mb-0.5">{k}</div>
                <div className="font-semibold text-primary-dark">{String(v)}</div>
              </div>
            ))}
          </div>
        </CardContent>
      </Card>

      <Alert type="info">
        Label cluster <strong>C1</strong>, <strong>C2</strong>, dan <strong>C3</strong> merupakan
        identitas hasil algoritma K-Means dan bukan urutan tingkat beban kerja.
      </Alert>

      {/* Cluster Profile Cards */}
      <div>
        <h3 className="text-sm font-semibold text-primary-dark mb-3">Ringkasan Profil Cluster</h3>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
          {['C1', 'C2', 'C3'].map((label) => {
            const st = stats[label] || {}
            const ct = centroids[label] || {}
            return (
              <Card
                key={label}
                className="border-l-4"
                style={{ borderLeftColor: CLUSTER_COLORS[label] }}
              >
                <CardContent className="p-4 space-y-2.5 text-sm">
                  <div className="flex items-center justify-between">
                    <ClusterPill label={label} />
                    <span className="text-xs font-medium text-secondary">
                      {st.percentage?.toFixed(2) ?? 0}%
                    </span>
                  </div>
                  <div className="flex justify-between pt-1">
                    <span className="text-secondary">Jumlah Anggota</span>
                    <span className="font-semibold text-primary-dark">{st.count ?? 0} guru</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-secondary">Rata-rata Jam Mengajar</span>
                    <span className="font-semibold text-primary-dark">
                      {st.mean_jam_mengajar != null ? `${st.mean_jam_mengajar.toFixed(2)} jam` : '—'}
                    </span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-secondary">Rata-rata Jam Ekuivalen</span>
                    <span className="font-semibold text-primary-dark">
                      {st.mean_jam_ekuivalen != null ? `${st.mean_jam_ekuivalen.toFixed(2)} jam` : '—'}
                    </span>
                  </div>
                  <div className="pt-2 border-t border-border/60 text-xs text-secondary flex justify-between">
                    <span>Centroid Z-Score:</span>
                    <span className="font-mono text-primary-dark">
                      ({ct.z_jam_mengajar?.toFixed(4) ?? '—'}, {ct.z_jam_ekuivalen?.toFixed(4) ?? '—'})
                    </span>
                  </div>
                </CardContent>
              </Card>
            )
          })}
        </div>
      </div>
    </div>
  )
}

// ─── Tab 2: Visualisasi Cluster ───────────────────────────────────────────────
function TabVisualisasi({ runId, summary }) {
  const [scatterData, setScatterData] = useState({ C1: [], C2: [], C3: [] })
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!runId) return
    setLoading(true)
    clusteringService
      .getResults(runId, { per_page: 10000 })
      .then((res) => {
        const rows = res.data?.data || []
        const grouped = { C1: [], C2: [], C3: [] }
        rows.forEach((r) => {
          const label = r.cluster_label
          if (grouped[label]) {
            grouped[label].push({
              x: r.z_jam_mengajar,
              y: r.z_jam_ekuivalen,
              name: r['Nama Guru SMA'] || '—',
              school: r['Nama Sekolah SMA'] || '—',
              jamMengajar: r['Jumlah Jam Mengajar/Minggu'],
              jamEkuivalen: r['Jam Ekuivalen Tugas Tambahan'],
              cluster: label,
            })
          }
        })
        setScatterData(grouped)
        setLoading(false)
      })
      .catch(() => setLoading(false))
  }, [runId])

  const stats = summary?.cluster_stats || {}
  const centroids = summary?.centroids || {}
  const centroidPoints = Object.entries(centroids).map(([label, c]) => ({
    x: c.z_jam_mengajar,
    y: c.z_jam_ekuivalen,
    label,
  }))

  const pieData = ['C1', 'C2', 'C3'].map((label) => ({
    name: label,
    value: stats[label]?.count || 0,
    fill: CLUSTER_COLORS[label],
  }))

  const ScatterTooltip = ({ active, payload }) => {
    if (!active || !payload?.length) return null
    const d = payload[0]?.payload || {}
    if (d.label && d.name == null) {
      return (
        <div className="bg-white border border-border rounded-lg shadow-lg p-3 text-xs">
          <div className="font-bold text-primary-dark mb-1">Centroid {d.label}</div>
          <div>Z Jam Mengajar: <strong>{d.x?.toFixed(4)}</strong></div>
          <div>Z Jam Ekuivalen: <strong>{d.y?.toFixed(4)}</strong></div>
        </div>
      )
    }
    return (
      <div className="bg-white border border-border rounded-lg shadow-lg p-3 text-xs max-w-64">
        <div className="font-semibold text-primary-dark mb-0.5 truncate">{d.name}</div>
        <div className="text-secondary mb-1.5 truncate">{d.school}</div>
        <div className="space-y-0.5">
          <div>Cluster: <ClusterPill label={d.cluster} /></div>
          <div>Z Jam Mengajar: <strong>{d.x?.toFixed(4)}</strong></div>
          <div>Z Jam Ekuivalen: <strong>{d.y?.toFixed(4)}</strong></div>
          {d.jamMengajar != null && <div>Jam Mengajar: <strong>{d.jamMengajar}</strong></div>}
          {d.jamEkuivalen != null && <div>Jam Ekuivalen: <strong>{Number(d.jamEkuivalen).toFixed(2)}</strong></div>}
        </div>
      </div>
    )
  }

  if (loading) return <div className="flex justify-center py-16"><Spinner /></div>

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <div>
            <h3 className="text-sm font-semibold text-primary-dark">
              Scatter Plot Hasil K-Means Clustering
            </h3>
            <p className="text-xs text-secondary mt-1">
              Sumbu X: <code>z_jam_mengajar</code> · Sumbu Y: <code>z_jam_ekuivalen</code> · Segitiga gelap menandai posisi Centroid akhir.
            </p>
          </div>
        </CardHeader>
        <CardContent>
          <ResponsiveContainer width="100%" height={420}>
            <ScatterChart margin={{ top: 16, right: 30, bottom: 32, left: 12 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#E5EAE7" />
              <XAxis
                type="number"
                dataKey="x"
                name="Z Jam Mengajar"
                label={{ value: 'Z-Score Jam Mengajar', position: 'insideBottom', offset: -16, fontSize: 12 }}
                tick={{ fontSize: 11 }}
              />
              <YAxis
                type="number"
                dataKey="y"
                name="Z Jam Ekuivalen"
                label={{ value: 'Z-Score Jam Ekuivalen', angle: -90, position: 'insideLeft', offset: 10, fontSize: 12 }}
                tick={{ fontSize: 11 }}
              />
              <Tooltip content={<ScatterTooltip />} />
              <Legend verticalAlign="top" height={36} />
              {['C1', 'C2', 'C3'].map((label) => (
                <Scatter
                  key={label}
                  name={`Cluster ${label}`}
                  data={scatterData[label] || []}
                  fill={CLUSTER_COLORS[label]}
                  fillOpacity={0.75}
                />
              ))}
              <Scatter
                name="Centroid"
                data={centroidPoints}
                fill="#24342E"
                shape={(props) => {
                  const { cx, cy } = props
                  if (cx == null || cy == null) return null
                  return (
                    <polygon
                      points={`${cx},${cy - 9} ${cx + 8},${cy + 6} ${cx - 8},${cy + 6}`}
                      fill="#24342E"
                      stroke="#FFFFFF"
                      strokeWidth={1.5}
                    />
                  )
                }}
              />
            </ScatterChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <h3 className="text-sm font-semibold text-primary-dark">Distribusi Anggota Cluster</h3>
        </CardHeader>
        <CardContent>
          <div className="flex flex-col md:flex-row items-center gap-8">
            <div className="w-[260px] h-[260px] flex-shrink-0">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie
                    data={pieData}
                    cx="50%"
                    cy="50%"
                    innerRadius={60}
                    outerRadius={100}
                    dataKey="value"
                    nameKey="name"
                    label={({ name, percent }) => `${name}: ${(percent * 100).toFixed(1)}%`}
                    labelLine={false}
                  >
                    {pieData.map((entry, idx) => (
                      <Cell key={idx} fill={entry.fill} />
                    ))}
                  </Pie>
                  <Tooltip formatter={(v) => [`${v} guru`, 'Jumlah']} />
                </PieChart>
              </ResponsiveContainer>
            </div>
            <div className="space-y-4 flex-1 w-full">
              {['C1', 'C2', 'C3'].map((label) => {
                const st = stats[label] || {}
                return (
                  <div key={label} className="space-y-1">
                    <div className="flex justify-between text-sm">
                      <span className="font-semibold text-primary-dark flex items-center gap-2">
                        <span
                          className="w-3 h-3 rounded-sm inline-block"
                          style={{ backgroundColor: CLUSTER_COLORS[label] }}
                        />
                        Cluster {label}
                      </span>
                      <span className="text-secondary">
                        <strong className="text-primary-dark">{st.count || 0}</strong> guru ({st.percentage?.toFixed(2) || 0}%)
                      </span>
                    </div>
                    <div className="h-2.5 rounded-full bg-surface overflow-hidden">
                      <div
                        className="h-full rounded-full transition-all"
                        style={{
                          width: `${st.percentage || 0}%`,
                          backgroundColor: CLUSTER_COLORS[label],
                        }}
                      />
                    </div>
                  </div>
                )
              })}
            </div>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}

// ─── Tab 3: Iterasi Centroid ──────────────────────────────────────────────────
function TabIterasi({ runId }) {
  const [iterations, setIterations] = useState([])
  const [loading, setLoading] = useState(true)
  const [filterCluster, setFilterCluster] = useState('all')

  useEffect(() => {
    if (!runId) return
    setLoading(true)
    clusteringService
      .getIterations(runId)
      .then((res) => {
        setIterations(res.data?.iterations || [])
        setLoading(false)
      })
      .catch(() => setLoading(false))
  }, [runId])

  if (loading) return <div className="flex justify-center py-16"><Spinner /></div>

  const lineData = iterations.map((it) => ({
    iter: it.iteration,
    'C1-JM': it.C1?.[0],
    'C1-JE': it.C1?.[1],
    'C2-JM': it.C2?.[0],
    'C2-JE': it.C2?.[1],
    'C3-JM': it.C3?.[0],
    'C3-JE': it.C3?.[1],
  }))

  const lines = [
    { key: 'C1-JM', label: 'C1 Z-Jam Mengajar',  color: '#406D5A', dash: '' },
    { key: 'C1-JE', label: 'C1 Z-Jam Ekuivalen', color: '#406D5A', dash: '5 5' },
    { key: 'C2-JM', label: 'C2 Z-Jam Mengajar',  color: '#D4A017', dash: '' },
    { key: 'C2-JE', label: 'C2 Z-Jam Ekuivalen', color: '#D4A017', dash: '5 5' },
    { key: 'C3-JM', label: 'C3 Z-Jam Mengajar',  color: '#84B39A', dash: '' },
    { key: 'C3-JE', label: 'C3 Z-Jam Ekuivalen', color: '#84B39A', dash: '5 5' },
  ].filter((l) => filterCluster === 'all' || l.key.startsWith(filterCluster))

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 w-full">
            <div>
              <h3 className="text-sm font-semibold text-primary-dark">Pergerakan Centroid per Iterasi</h3>
              <p className="text-xs text-secondary mt-1">
                {iterations.length} titik iterasi · Iterasi 0 merupakan centroid inisialisasi K-Means++
              </p>
            </div>
            <div className="flex gap-1.5 flex-wrap">
              {['all', 'C1', 'C2', 'C3'].map((c) => (
                <button
                  key={c}
                  onClick={() => setFilterCluster(c)}
                  className={`px-3 py-1 rounded-full text-xs font-medium border transition-colors ${
                    filterCluster === c
                      ? 'bg-primary text-white border-primary'
                      : 'border-border text-secondary hover:border-primary'
                  }`}
                >
                  {c === 'all' ? 'Semua' : `Cluster ${c}`}
                </button>
              ))}
            </div>
          </div>
        </CardHeader>
        <CardContent>
          <ResponsiveContainer width="100%" height={360}>
            <LineChart data={lineData} margin={{ top: 10, right: 20, bottom: 24, left: 10 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#E5EAE7" />
              <XAxis
                dataKey="iter"
                label={{ value: 'Iterasi', position: 'insideBottom', offset: -12, fontSize: 11 }}
                tick={{ fontSize: 11 }}
              />
              <YAxis tick={{ fontSize: 11 }} />
              <Tooltip formatter={(v, name) => [v != null ? Number(v).toFixed(6) : '—', name]} />
              <Legend />
              {lines.map((l) => (
                <Line
                  key={l.key}
                  type="monotone"
                  dataKey={l.key}
                  name={l.label}
                  stroke={l.color}
                  strokeDasharray={l.dash || undefined}
                  dot={{ r: 2.5 }}
                  strokeWidth={2}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <h3 className="text-sm font-semibold text-primary-dark">Riwayat Koordinat Centroid</h3>
        </CardHeader>
        <CardContent>
          <div className="overflow-x-auto max-h-96 overflow-y-auto border border-border rounded-lg">
            <table className="w-full text-xs border-collapse">
              <thead className="sticky top-0 bg-surface z-10">
                <tr>
                  <Th>Iterasi</Th>
                  <Th>C1 Z-JM</Th>
                  <Th>C1 Z-JE</Th>
                  <Th>C2 Z-JM</Th>
                  <Th>C2 Z-JE</Th>
                  <Th>C3 Z-JM</Th>
                  <Th>C3 Z-JE</Th>
                </tr>
              </thead>
              <tbody>
                {iterations.map((it) => (
                  <tr
                    key={it.iteration}
                    className={it.iteration === 0 ? 'bg-blue-50/60' : 'hover:bg-surface/60'}
                  >
                    <Td className="font-semibold">
                      {it.iteration === 0 ? '0 (Init)' : it.iteration}
                    </Td>
                    <Td className="font-mono">{it.C1?.[0]?.toFixed(6) ?? '—'}</Td>
                    <Td className="font-mono">{it.C1?.[1]?.toFixed(6) ?? '—'}</Td>
                    <Td className="font-mono">{it.C2?.[0]?.toFixed(6) ?? '—'}</Td>
                    <Td className="font-mono">{it.C2?.[1]?.toFixed(6) ?? '—'}</Td>
                    <Td className="font-mono">{it.C3?.[0]?.toFixed(6) ?? '—'}</Td>
                    <Td className="font-mono">{it.C3?.[1]?.toFixed(6) ?? '—'}</Td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </CardContent>
      </Card>
    </div>
  )
}

// ─── Tab 4: Perbandingan Inertia ──────────────────────────────────────────────
function TabInertia({ runId }) {
  const [trials, setTrials] = useState([])
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    if (!runId) return
    setLoading(true)
    clusteringService
      .getInertiaTrials(runId)
      .then((res) => {
        setTrials(res.data?.trials || [])
        setLoading(false)
      })
      .catch(() => setLoading(false))
  }, [runId])

  if (loading) return <div className="flex justify-center py-16"><Spinner /></div>

  const inertias = trials.map((t) => t.inertia).filter((v) => v != null)
  const minI = inertias.length ? Math.min(...inertias) : 0
  const maxI = inertias.length ? Math.max(...inertias) : 0
  const meanI = inertias.length ? inertias.reduce((a, b) => a + b, 0) / inertias.length : 0

  const BarTooltip = ({ active, payload }) => {
    if (!active || !payload?.length) return null
    const d = payload[0]?.payload || {}
    return (
      <div className="bg-white border border-border rounded-lg shadow p-2.5 text-xs">
        <div className="font-semibold text-primary-dark">Percobaan {d.trial}</div>
        <div>Seed: {d.seed}</div>
        <div>Inertia: <strong>{d.inertia?.toFixed(6)}</strong></div>
        <div>Iterasi: {d.n_iterations}</div>
        <div>Konvergen: {d.converged ? 'Ya' : 'Tidak'}</div>
        {d.is_best && <div className="text-primary font-semibold mt-1">★ Model Terbaik</div>}
      </div>
    )
  }

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {[
          { label: 'Inertia Minimum (Terbaik)', value: minI.toFixed(6) },
          { label: 'Inertia Maksimum', value: maxI.toFixed(6) },
          { label: 'Inertia Rata-rata', value: meanI.toFixed(6) },
          { label: 'Rentang Inertia', value: (maxI - minI).toFixed(6) },
        ].map((s) => (
          <Card key={s.label}>
            <CardContent className="p-4">
              <div className="text-xs text-secondary mb-1">{s.label}</div>
              <div className="text-base font-bold font-mono text-primary-dark">{s.value}</div>
            </CardContent>
          </Card>
        ))}
      </div>

      <Card>
        <CardHeader>
          <div>
            <h3 className="text-sm font-semibold text-primary-dark">
              Perbandingan Inertia 10 Percobaan Inisialisasi
            </h3>
            <p className="text-xs text-secondary mt-1">
              Percobaan dengan nilai inertia (WCSS) terendah dipilih sebagai hasil clustering terbaik.
            </p>
          </div>
        </CardHeader>
        <CardContent>
          <ResponsiveContainer width="100%" height={320}>
            <BarChart data={trials} margin={{ top: 20, right: 20, bottom: 10, left: 10 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#E5EAE7" />
              <XAxis dataKey="trial" tickFormatter={(v) => `P${v}`} tick={{ fontSize: 11 }} />
              <YAxis domain={['auto', 'auto']} tick={{ fontSize: 11 }} />
              <Tooltip content={<BarTooltip />} />
              <Bar dataKey="inertia" radius={[4, 4, 0, 0]}>
                {trials.map((t, i) => (
                  <Cell key={i} fill={t.is_best ? '#406D5A' : '#C3D0C9'} />
                ))}
                <LabelList
                  dataKey="trial"
                  position="top"
                  formatter={(v) => (trials.find((t) => t.trial === v)?.is_best ? '★' : '')}
                  style={{ fontSize: 14, fill: '#406D5A' }}
                />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <h3 className="text-sm font-semibold text-primary-dark">Detail 10 Percobaan</h3>
        </CardHeader>
        <CardContent>
          <Table>
            <thead>
              <tr>
                <Th>Percobaan</Th>
                <Th>Seed</Th>
                <Th>Inertia</Th>
                <Th>Iterasi</Th>
                <Th>Konvergen</Th>
                <Th>Status</Th>
              </tr>
            </thead>
            <tbody>
              {trials.map((t) => (
                <tr key={t.trial} className={t.is_best ? 'bg-green-50/70' : 'hover:bg-surface/50'}>
                  <Td className="font-medium">Percobaan {t.trial}</Td>
                  <Td className="font-mono text-xs">{t.seed}</Td>
                  <Td className="font-mono text-xs">{t.inertia?.toFixed(6) ?? '—'}</Td>
                  <Td>{t.n_iterations ?? '—'}</Td>
                  <Td>
                    {t.converged ? (
                      <Badge variant="success">Ya</Badge>
                    ) : (
                      <Badge variant="warning">Maks Iter</Badge>
                    )}
                  </Td>
                  <Td>
                    {t.is_best && <Badge variant="admin">★ Terbaik</Badge>}
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        </CardContent>
      </Card>
    </div>
  )
}

// ─── Tab 5: Statistik Cluster ─────────────────────────────────────────────────
function TabStatistik({ summary }) {
  if (!summary) return <div className="flex justify-center py-16"><Spinner /></div>

  const stats = summary.cluster_stats || {}
  const centroids = summary.centroids || {}

  return (
    <div className="space-y-6">
      <Card>
        <CardHeader>
          <h3 className="text-sm font-semibold text-primary-dark">Tabel Centroid dan Statistik Cluster</h3>
        </CardHeader>
        <CardContent>
          <Table>
            <thead>
              <tr>
                <Th>Cluster</Th>
                <Th>Z Jam Mengajar</Th>
                <Th>Z Jam Ekuivalen</Th>
                <Th>Mean Jam Mengajar</Th>
                <Th>Mean Jam Ekuivalen</Th>
                <Th>Jumlah Anggota</Th>
                <Th>Persentase</Th>
              </tr>
            </thead>
            <tbody>
              {['C1', 'C2', 'C3'].map((label) => {
                const ct = centroids[label] || {}
                const st = stats[label] || {}
                return (
                  <tr key={label} className="hover:bg-surface/60">
                    <Td><ClusterPill label={label} /></Td>
                    <Td className="font-mono text-xs">{ct.z_jam_mengajar?.toFixed(6) ?? '—'}</Td>
                    <Td className="font-mono text-xs">{ct.z_jam_ekuivalen?.toFixed(6) ?? '—'}</Td>
                    <Td>{st.mean_jam_mengajar != null ? st.mean_jam_mengajar.toFixed(2) : '—'}</Td>
                    <Td>{st.mean_jam_ekuivalen != null ? st.mean_jam_ekuivalen.toFixed(2) : '—'}</Td>
                    <Td className="font-semibold">{st.count ?? 0}</Td>
                    <Td>{st.percentage?.toFixed(2) ?? 0}%</Td>
                  </tr>
                )
              })}
            </tbody>
          </Table>
        </CardContent>
      </Card>

      <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
        {['C1', 'C2', 'C3'].map((label) => {
          const st = stats[label] || {}
          const ct = centroids[label] || {}
          return (
            <Card key={label}>
              <CardContent className="p-5 space-y-3">
                <div className="flex items-center gap-3">
                  <div
                    className="w-10 h-10 rounded-full flex items-center justify-center font-bold text-sm"
                    style={{ backgroundColor: CLUSTER_COLORS[label], color: CLUSTER_TEXT[label] }}
                  >
                    {label}
                  </div>
                  <div>
                    <div className="font-semibold text-primary-dark text-sm">Cluster {label}</div>
                    <div className="text-xs text-secondary">{st.count ?? 0} anggota ({st.percentage?.toFixed(2) ?? 0}%)</div>
                  </div>
                </div>
                <div className="space-y-2 pt-2 border-t border-border/60 text-xs">
                  {[
                    ['Mean Jam Mengajar', st.mean_jam_mengajar != null ? `${st.mean_jam_mengajar.toFixed(2)} jam` : '—'],
                    ['Min / Max Jam Mengajar', st.min_jam_mengajar != null ? `${st.min_jam_mengajar.toFixed(1)} – ${st.max_jam_mengajar.toFixed(1)}` : '—'],
                    ['Mean Jam Ekuivalen', st.mean_jam_ekuivalen != null ? `${st.mean_jam_ekuivalen.toFixed(2)} jam` : '—'],
                    ['Min / Max Jam Ekuivalen', st.min_jam_ekuivalen != null ? `${st.min_jam_ekuivalen.toFixed(1)} – ${st.max_jam_ekuivalen.toFixed(1)}` : '—'],
                    ['Centroid Z Jam Mengajar', ct.z_jam_mengajar?.toFixed(6) ?? '—'],
                    ['Centroid Z Jam Ekuivalen', ct.z_jam_ekuivalen?.toFixed(6) ?? '—'],
                  ].map(([k, v]) => (
                    <div key={k} className="flex justify-between">
                      <span className="text-secondary">{k}</span>
                      <span className="font-medium text-primary-dark">{v}</span>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          )
        })}
      </div>
    </div>
  )
}

// ─── Tab 6: Tabel Hasil (TanStack Table) ───────────────────────────────────────
function TabTabel({ runId }) {
  const [data, setData] = useState([])
  const [total, setTotal] = useState(0)
  const [page, setPage] = useState(1)
  const [totalPages, setTotalPages] = useState(1)
  const [search, setSearch] = useState('')
  const [cluster, setCluster] = useState('')
  const [school, setSchool] = useState('')
  const [schools, setSchools] = useState([])
  const [sortCol, setSortCol] = useState('')
  const [sortDir, setSortDir] = useState('asc')
  const [loading, setLoading] = useState(true)
  const [selected, setSelected] = useState(null)
  const perPage = 50

  useEffect(() => {
    if (!runId) return
    clusteringService
      .getSchools(runId)
      .then((res) => setSchools(res.data?.schools || []))
      .catch(() => {})
  }, [runId])

  const fetchData = useCallback(() => {
    if (!runId) return
    setLoading(true)
    clusteringService
      .getResults(runId, {
        page,
        per_page: perPage,
        search,
        cluster,
        school,
        sort_col: sortCol,
        sort_dir: sortDir,
      })
      .then((res) => {
        const r = res.data
        setData(r.data || [])
        setTotal(r.total || 0)
        setTotalPages(r.total_pages || 1)
        setLoading(false)
      })
      .catch(() => setLoading(false))
  }, [runId, page, search, cluster, school, sortCol, sortDir])

  useEffect(() => { fetchData() }, [fetchData])

  const toggleSort = (colKey) => {
    if (sortCol === colKey) {
      setSortDir((d) => (d === 'asc' ? 'desc' : 'asc'))
    } else {
      setSortCol(colKey)
      setSortDir('asc')
    }
    setPage(1)
  }

  const columns = useMemo(
    () => [
      {
        id: 'row_num',
        header: 'No',
        cell: ({ row }) => (page - 1) * perPage + row.index + 1,
        sortable: false,
      },
      {
        accessorKey: 'Nama Guru SMA',
        header: 'Nama Guru',
        sortable: true,
        cell: ({ getValue }) => (
          <span className="font-medium text-primary-dark">{getValue() || '—'}</span>
        ),
      },
      {
        accessorKey: 'Nama Sekolah SMA',
        header: 'Sekolah',
        sortable: true,
        cell: ({ getValue }) => (
          <span className="text-secondary">{getValue() || '—'}</span>
        ),
      },
      {
        accessorKey: 'cluster_label',
        header: 'Cluster',
        sortable: true,
        cell: ({ getValue }) => <ClusterPill label={getValue()} />,
      },
      {
        accessorKey: 'Jumlah Jam Mengajar/Minggu',
        header: 'Jam Mengajar',
        sortable: true,
        cell: ({ getValue }) => {
          const v = getValue()
          return v != null ? Number(v).toFixed(1) : '—'
        },
      },
      {
        accessorKey: 'Jam Ekuivalen Tugas Tambahan',
        header: 'Jam Ekuivalen',
        sortable: true,
        cell: ({ getValue }) => {
          const v = getValue()
          return v != null ? Number(v).toFixed(2) : '—'
        },
      },
      {
        accessorKey: 'z_jam_mengajar',
        header: 'Z Jam Mengajar',
        sortable: true,
        cell: ({ getValue }) => {
          const v = getValue()
          return <span className="font-mono">{v != null ? Number(v).toFixed(4) : '—'}</span>
        },
      },
      {
        accessorKey: 'z_jam_ekuivalen',
        header: 'Z Jam Ekuivalen',
        sortable: true,
        cell: ({ getValue }) => {
          const v = getValue()
          return <span className="font-mono">{v != null ? Number(v).toFixed(4) : '—'}</span>
        },
      },
    ],
    [page]
  )

  const table = useReactTable({
    data,
    columns,
    getCoreRowModel: getCoreRowModel(),
    manualSorting: true,
    manualPagination: true,
  })

  return (
    <div className="space-y-4">
      <Card>
        <CardContent className="p-3">
          <div className="flex flex-col sm:flex-row gap-3 items-stretch sm:items-center">
            <div className="relative flex-1">
              <Search className="h-4 w-4 text-secondary absolute left-3 top-3" />
              <input
                type="text"
                placeholder="Cari nama guru, sekolah, atau jabatan..."
                value={search}
                onChange={(e) => { setSearch(e.target.value); setPage(1) }}
                className="h-10 w-full rounded-lg border border-border bg-white pl-9 pr-3 text-sm text-primary-dark placeholder:text-border focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary"
              />
            </div>
            <select
              value={cluster}
              onChange={(e) => { setCluster(e.target.value); setPage(1) }}
              className="h-10 border border-border rounded-lg px-3 text-sm text-primary-dark bg-white focus:outline-none focus:ring-2 focus:ring-primary/30"
            >
              <option value="">Semua Cluster</option>
              <option value="C1">Cluster C1</option>
              <option value="C2">Cluster C2</option>
              <option value="C3">Cluster C3</option>
            </select>
            <select
              value={school}
              onChange={(e) => { setSchool(e.target.value); setPage(1) }}
              className="h-10 border border-border rounded-lg px-3 text-sm text-primary-dark bg-white focus:outline-none focus:ring-2 focus:ring-primary/30 max-w-60"
            >
              <option value="">Semua Sekolah</option>
              {schools.map((s) => (
                <option key={s} value={s}>{s}</option>
              ))}
            </select>
            <div className="text-xs text-secondary whitespace-nowrap px-1">
              <strong className="text-primary-dark">{total}</strong> data
            </div>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardContent className="p-0">
          <div className="overflow-auto rounded-xl" style={{ maxHeight: 540 }}>
            {loading ? (
              <div className="flex justify-center py-16"><Spinner /></div>
            ) : data.length === 0 ? (
              <div className="text-center py-12 text-sm text-secondary">
                Tidak ada data yang sesuai dengan filter.
              </div>
            ) : (
              <table className="w-full text-xs border-collapse">
                <thead className="sticky top-0 bg-primary-dark text-white z-10">
                  {table.getHeaderGroups().map((hg) => (
                    <tr key={hg.id}>
                      {hg.headers.map((header) => {
                        const colDef = header.column.columnDef
                        const colKey = colDef.accessorKey
                        const isSorted = sortCol === colKey
                        return (
                          <th
                            key={header.id}
                            onClick={() => colDef.sortable && toggleSort(colKey)}
                            className={`px-3 py-3 text-left font-semibold whitespace-nowrap ${
                              colDef.sortable ? 'cursor-pointer hover:bg-white/10 select-none' : ''
                            }`}
                          >
                            <div className="inline-flex items-center gap-1">
                              {flexRender(colDef.header, header.getContext())}
                              {colDef.sortable && (
                                isSorted ? (
                                  sortDir === 'asc' ? <ArrowUp className="h-3 w-3" /> : <ArrowDown className="h-3 w-3" />
                                ) : (
                                  <ArrowUpDown className="h-3 w-3 opacity-50" />
                                )
                              )}
                            </div>
                          </th>
                        )
                      })}
                    </tr>
                  ))}
                </thead>
                <tbody>
                  {table.getRowModel().rows.map((row) => (
                    <tr
                      key={row.id}
                      onClick={() => setSelected(row.original)}
                      className="border-b border-border/50 hover:bg-surface cursor-pointer"
                    >
                      {row.getVisibleCells().map((cell) => (
                        <td key={cell.id} className="px-3 py-2.5 whitespace-nowrap max-w-52 truncate">
                          {flexRender(cell.column.columnDef.cell, cell.getContext())}
                        </td>
                      ))}
                    </tr>
                  ))}
                </tbody>
              </table>
            )}
          </div>
        </CardContent>
      </Card>

      {totalPages > 1 && (
        <div className="flex items-center justify-between text-xs text-secondary">
          <span>Halaman {page} dari {totalPages}</span>
          <div className="flex gap-1.5">
            <Button size="sm" variant="outline" onClick={() => setPage(1)} disabled={page === 1}>«</Button>
            <Button size="sm" variant="outline" onClick={() => setPage((p) => Math.max(1, p - 1))} disabled={page === 1}>‹</Button>
            <Button size="sm" variant="outline" onClick={() => setPage((p) => Math.min(totalPages, p + 1))} disabled={page === totalPages}>›</Button>
            <Button size="sm" variant="outline" onClick={() => setPage(totalPages)} disabled={page === totalPages}>»</Button>
          </div>
        </div>
      )}

      {selected && (
        <Modal open={!!selected} onClose={() => setSelected(null)} title="Detail Hasil Guru">
          <div className="space-y-3 text-sm max-h-[70vh] overflow-y-auto">
            <div className="flex items-center gap-3 pb-3 border-b border-border">
              <div
                className="w-11 h-11 rounded-full flex items-center justify-center font-bold text-sm flex-shrink-0"
                style={{
                  backgroundColor: CLUSTER_COLORS[selected.cluster_label],
                  color: CLUSTER_TEXT[selected.cluster_label],
                }}
              >
                {selected.cluster_label}
              </div>
              <div className="min-w-0">
                <div className="font-semibold text-primary-dark truncate">{selected['Nama Guru SMA'] || '—'}</div>
                <div className="text-secondary text-xs truncate">{selected['Nama Sekolah SMA'] || '—'}</div>
              </div>
            </div>
            {Object.entries(selected).map(([k, v]) =>
              v != null && k !== 'Unnamed: 0' ? (
                <div key={k} className="flex justify-between gap-4 border-b border-border/40 pb-1.5 text-xs">
                  <span className="text-secondary">{k}</span>
                  <span className="font-medium text-primary-dark text-right">
                    {typeof v === 'number' ? v.toFixed(4) : String(v)}
                  </span>
                </div>
              ) : null
            )}
          </div>
        </Modal>
      )}
    </div>
  )
}

// ─── Access Management Modal ──────────────────────────────────────────────────
function AccessModal({ analysisId, open, onClose }) {
  const [access, setAccess] = useState([])
  const [allUsers, setAllUsers] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    if (!open || !analysisId) return
    setLoading(true)
    setError('')
    Promise.all([
      clusteringService.listAccess(analysisId),
      api.get('/users/'),
    ])
      .then(([accRes, usersRes]) => {
        setAccess(accRes.data?.access || [])
        setAllUsers((usersRes.data || []).filter((u) => u.role !== 'admin'))
        setLoading(false)
      })
      .catch(() => {
        setError('Gagal memuat daftar akses pengguna.')
        setLoading(false)
      })
  }, [open, analysisId])

  const grant = async (userId) => {
    try {
      await clusteringService.grantAccess(analysisId, userId)
      const res = await clusteringService.listAccess(analysisId)
      setAccess(res.data?.access || [])
    } catch {
      setError('Gagal memberikan akses.')
    }
  }

  const revoke = async (userId) => {
    try {
      await clusteringService.revokeAccess(analysisId, userId)
      setAccess((prev) => prev.filter((x) => x.user_id !== userId))
    } catch {
      setError('Gagal mencabut akses.')
    }
  }

  const hasAccess = (uid) => access.some((a) => a.user_id === uid)

  return (
    <Modal open={open} onClose={onClose} title="Kelola Akses Pengguna">
      {loading ? (
        <div className="flex justify-center py-8"><Spinner /></div>
      ) : (
        <div className="space-y-4">
          {error && <Alert type="error">{error}</Alert>}
          <p className="text-xs text-secondary">
            Pengguna biasa hanya dapat melihat hasil clustering untuk analisis yang diberikan akses oleh Admin.
          </p>
          <div className="space-y-2 max-h-64 overflow-y-auto">
            {allUsers.map((u) => (
              <div
                key={u.id}
                className="flex items-center justify-between p-2.5 rounded-lg border border-border"
              >
                <div>
                  <div className="text-sm font-medium text-primary-dark">{u.username}</div>
                  <div className="text-xs text-secondary">{u.role}</div>
                </div>
                {hasAccess(u.id) ? (
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => revoke(u.id)}
                    className="text-red-600 border-red-300 hover:bg-red-50"
                  >
                    Cabut Akses
                  </Button>
                ) : (
                  <Button size="sm" onClick={() => grant(u.id)}>
                    Beri Akses
                  </Button>
                )}
              </div>
            ))}
            {allUsers.length === 0 && (
              <p className="text-xs text-secondary text-center py-4">
                Belum ada akun pengguna non-admin terdaftar.
              </p>
            )}
          </div>
        </div>
      )}
    </Modal>
  )
}

// ─── Export School Filter Modal ───────────────────────────────────────────────
function ExportSchoolModal({ runId, format, open, exporting, onClose, onConfirm }) {
  const [schools, setSchools] = useState([])
  const [loading, setLoading] = useState(false)
  const [search, setSearch] = useState('')
  const [selected, setSelected] = useState(new Set())

  useEffect(() => {
    if (!open || !runId) return
    setLoading(true)
    setSearch('')
    clusteringService
      .getSchools(runId)
      .then((res) => {
        const list = res.data?.schools || []
        setSchools(list)
        setSelected(new Set(list))
      })
      .catch(() => {
        setSchools([])
        setSelected(new Set())
      })
      .finally(() => setLoading(false))
  }, [open, runId])

  const filteredSchools = useMemo(() => {
    const q = search.trim().toLowerCase()
    if (!q) return schools
    return schools.filter((s) => s.toLowerCase().includes(q))
  }, [schools, search])

  const allSelected = schools.length > 0 && selected.size === schools.length

  const toggleAll = () => {
    if (allSelected) {
      setSelected(new Set())
    } else {
      setSelected(new Set(schools))
    }
  }

  const toggleSchool = (name) => {
    setSelected((prev) => {
      const next = new Set(prev)
      if (next.has(name)) next.delete(name)
      else next.add(name)
      return next
    })
  }

  const handleConfirm = () => {
    if (selected.size === 0) return
    const payload = allSelected ? [] : Array.from(selected)
    onConfirm(payload)
  }

  const isExcel = format === 'excel'

  return (
    <Modal
      open={open}
      onClose={onClose}
      title={isExcel ? 'Pilih Sekolah — Export Excel' : 'Pilih Sekolah — Export PDF'}
    >
      {loading ? (
        <div className="flex justify-center py-8"><Spinner /></div>
      ) : (
        <div className="space-y-4">
          <p className="text-xs text-secondary">
            Pilih satu, beberapa, atau semua sekolah yang datanya ingin dimasukkan ke dalam file{' '}
            <strong>{isExcel ? 'Excel' : 'PDF'}</strong>. File hanya akan berisi daftar data guru sesuai sekolah terpilih.
          </p>

          <div className="relative">
            <Search className="h-4 w-4 text-secondary absolute left-3 top-2.5" />
            <input
              type="text"
              placeholder="Cari nama sekolah..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="h-9 w-full rounded-lg border border-border bg-white pl-9 pr-3 text-sm text-primary-dark placeholder:text-border focus:outline-none focus:ring-2 focus:ring-primary/30 focus:border-primary"
            />
          </div>

          <div className="flex items-center justify-between px-3 py-2 rounded-lg bg-surface border border-border">
            <label className="flex items-center gap-2.5 cursor-pointer select-none text-sm font-semibold text-primary-dark">
              <input
                type="checkbox"
                checked={allSelected}
                onChange={toggleAll}
                className="h-4 w-4 rounded border-border text-primary focus:ring-primary"
              />
              Pilih Semua Sekolah ({schools.length})
            </label>
            <span className="text-xs text-secondary">
              Terpilih: <strong className="text-primary-dark">{selected.size}</strong>
            </span>
          </div>

          <div className="max-h-60 overflow-y-auto divide-y divide-border/50 border border-border rounded-lg">
            {filteredSchools.length === 0 ? (
              <p className="text-xs text-secondary text-center py-6">
                {schools.length === 0 ? 'Tidak ada daftar sekolah.' : 'Sekolah tidak ditemukan.'}
              </p>
            ) : (
              filteredSchools.map((name) => (
                <label
                  key={name}
                  className="flex items-center gap-2.5 px-3 py-2 text-sm text-primary-dark hover:bg-surface cursor-pointer select-none"
                >
                  <input
                    type="checkbox"
                    checked={selected.has(name)}
                    onChange={() => toggleSchool(name)}
                    className="h-4 w-4 rounded border-border text-primary focus:ring-primary flex-shrink-0"
                  />
                  <span className="truncate">{name}</span>
                </label>
              ))
            )}
          </div>

          <div className="flex items-center justify-end gap-2 pt-2 border-t border-border">
            <Button variant="outline" size="sm" onClick={onClose} disabled={!!exporting}>
              Batal
            </Button>
            <Button
              variant="primary"
              size="sm"
              disabled={selected.size === 0}
              loading={!!exporting}
              onClick={handleConfirm}
            >
              {isExcel ? <FileSpreadsheet className="h-4 w-4" /> : <FileText className="h-4 w-4" />}
              {isExcel ? 'Download Excel' : 'Download PDF'}
            </Button>
          </div>
        </div>
      )}
    </Modal>
  )
}

// ─── Main ClusteringPage ──────────────────────────────────────────────────────
export default function ClusteringPage() {
  const { isAdmin } = useAuth()

  const [analyses, setAnalyses] = useState([])
  const [runs, setRuns] = useState([])
  const [loadingList, setLoadingList] = useState(true)
  const [selectedRunId, setSelectedRunId] = useState(null)
  const [activeTab, setActiveTab] = useState('ringkasan')
  const [summary, setSummary] = useState(null)
  const [runDetail, setRunDetail] = useState(null)
  const [runError, setRunError] = useState('')
  const [runningId, setRunningId] = useState(null)
  const [runningAnalysisId, setRunningAnalysisId] = useState(null)
  const [accessModalOpen, setAccessModalOpen] = useState(false)
  const [exportModalFormat, setExportModalFormat] = useState(null) // 'excel' | 'pdf' | null
  const [exporting, setExporting] = useState('')
  const pollRef = useRef(null)

  const fetchList = useCallback(() => {
    Promise.all([
      clusteringService.listAvailableAnalyses(),
      clusteringService.listRuns(),
    ])
      .then(([anaRes, runRes]) => {
        setAnalyses(anaRes.data || [])
        setRuns(runRes.data || [])
        setLoadingList(false)
      })
      .catch(() => setLoadingList(false))
  }, [])

  useEffect(() => { fetchList() }, [fetchList])

  const loadRunData = useCallback((runId) => {
    Promise.all([
      clusteringService.getSummary(runId),
      clusteringService.getRun(runId),
    ])
      .then(([sumRes, runRes]) => {
        setSummary(sumRes.data)
        setRunDetail(runRes.data)
      })
      .catch((err) => {
        setRunError(err.response?.data?.detail || 'Gagal memuat detail hasil clustering.')
      })
  }, [])

  useEffect(() => {
    if (!runningId) return
    pollRef.current = setInterval(() => {
      clusteringService
        .getRun(runningId)
        .then((res) => {
          const r = res.data
          if (r.status === 'completed' || r.status === 'failed') {
            clearInterval(pollRef.current)
            setRunningId(null)
            setRunningAnalysisId(null)
            fetchList()
            if (r.status === 'completed') {
              setSelectedRunId(runningId)
              setActiveTab('ringkasan')
              loadRunData(runningId)
            } else {
              setRunError(r.error_message || 'Clustering gagal dijalankan.')
            }
          }
        })
        .catch(() => {})
    }, 1000)
    return () => clearInterval(pollRef.current)
  }, [runningId, fetchList, loadRunData])

  const handleRun = async (analysisId) => {
    setRunError('')
    setRunningAnalysisId(analysisId)
    try {
      const res = await clusteringService.runClustering(analysisId)
      setRunningId(res.data.run_id)
      fetchList()
    } catch (e) {
      setRunningAnalysisId(null)
      setRunError(e.response?.data?.detail || 'Gagal memulai proses clustering.')
    }
  }

  const handleSelectRun = (runId) => {
    setRunError('')
    setSelectedRunId(runId)
    setActiveTab('ringkasan')
    setSummary(null)
    setRunDetail(null)
    loadRunData(runId)
  }

  const handleBack = () => {
    setSelectedRunId(null)
    setSummary(null)
    setRunDetail(null)
    setActiveTab('ringkasan')
    fetchList()
  }

  const handleConfirmExport = async (selectedSchools) => {
    const fmt = exportModalFormat
    if (!fmt) return
    setExporting(fmt)
    try {
      if (fmt === 'excel') {
        const res = await clusteringService.exportExcel(selectedRunId, selectedSchools)
        downloadBlob(
          res.data,
          `clustering_run_${selectedRunId}.xlsx`,
          'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
        )
      } else {
        const res = await clusteringService.exportPdf(selectedRunId, selectedSchools)
        downloadBlob(res.data, `clustering_run_${selectedRunId}.pdf`, 'application/pdf')
      }
      setExportModalFormat(null)
    } catch {
      setRunError(`Gagal mengekspor ${fmt === 'excel' ? 'Excel' : 'PDF'}.`)
    } finally {
      setExporting('')
    }
  }

  const selectedAnalysisId = runDetail?.analysis_id

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3">
        <div>
          {selectedRunId ? (
            <div className="flex items-center gap-2 flex-wrap">
              <button
                onClick={handleBack}
                className="inline-flex items-center gap-1 text-secondary hover:text-primary transition-colors text-sm font-medium"
              >
                <ArrowLeft className="h-4 w-4" /> Kembali
              </button>
              <span className="text-border">/</span>
              <h1 className="text-xl font-bold text-primary-dark">
                Hasil Clustering #{selectedRunId}
              </h1>
              {runDetail && <StatusBadge status={runDetail.status} />}
            </div>
          ) : (
            <>
              <h1 className="text-xl font-bold text-primary-dark">Hasil Clustering</h1>
              <p className="text-sm text-secondary mt-1">
                Pengelompokan beban kerja guru menggunakan K-Means Clustering (K = 3: C1, C2, C3)
              </p>
            </>
          )}
        </div>
        {selectedRunId && runDetail?.status === 'completed' && (
          <div className="flex gap-2 flex-wrap">
            {isAdmin && (
              <Button variant="outline" size="sm" onClick={() => setAccessModalOpen(true)}>
                <Users className="h-4 w-4" />
                Kelola Akses
              </Button>
            )}
            <Button
              variant="outline"
              size="sm"
              onClick={() => setExportModalFormat('excel')}
              loading={exporting === 'excel'}
            >
              <FileSpreadsheet className="h-4 w-4" />
              Export Excel
            </Button>
            <Button
              variant="outline"
              size="sm"
              onClick={() => setExportModalFormat('pdf')}
              loading={exporting === 'pdf'}
            >
              <FileText className="h-4 w-4" />
              Export PDF
            </Button>
          </div>
        )}
      </div>

      {runningId && (
        <Alert type="info">
          <div className="flex items-center gap-2">
            <Loader2 className="h-4 w-4 animate-spin" />
            <span>K-Means Clustering sedang dijalankan (Run #{runningId})...</span>
          </div>
        </Alert>
      )}

      {runError && (
        <Alert type="error" onClose={() => setRunError('')}>{runError}</Alert>
      )}

      {!selectedRunId ? (
        <AnalysisPicker
          analyses={analyses}
          runs={runs}
          isAdmin={isAdmin}
          onSelect={handleSelectRun}
          onRun={handleRun}
          loading={loadingList}
          runningAnalysisId={runningAnalysisId}
        />
      ) : (
        <div className="space-y-4">
          {runDetail && (
            <div className="flex flex-wrap gap-x-6 gap-y-2 text-xs text-secondary bg-white rounded-xl px-4 py-3 border border-border">
              <span>Analisis: <strong className="text-primary-dark">{summary?.analysis_name || `#${runDetail.analysis_id}`}</strong></span>
              <span>Dataset: <strong className="text-primary-dark">{summary?.dataset_name || '—'}</strong></span>
              <span>Total Data: <strong className="text-primary-dark">{runDetail.total_data ?? '—'}</strong></span>
              <span>Konvergen: <strong className="text-primary-dark">{runDetail.converged ? 'Ya' : 'Tidak'}</strong></span>
              {runDetail.completed_at && (
                <span>Selesai: <strong className="text-primary-dark">{new Date(runDetail.completed_at).toLocaleString('id-ID')}</strong></span>
              )}
            </div>
          )}

          {/* 6-Tab Navigation */}
          <div className="border-b border-border bg-white rounded-t-xl px-2">
            <div className="flex gap-1 overflow-x-auto">
              {TABS.map((tab) => (
                <button
                  key={tab.id}
                  onClick={() => setActiveTab(tab.id)}
                  className={`px-4 py-3 text-sm font-medium whitespace-nowrap border-b-2 transition-colors ${
                    activeTab === tab.id
                      ? 'border-primary text-primary'
                      : 'border-transparent text-secondary hover:text-primary-dark'
                  }`}
                >
                  {tab.label}
                </button>
              ))}
            </div>
          </div>

          <div>
            {activeTab === 'ringkasan'   && <TabRingkasan summary={summary} />}
            {activeTab === 'visualisasi' && <TabVisualisasi runId={selectedRunId} summary={summary} />}
            {activeTab === 'iterasi'     && <TabIterasi runId={selectedRunId} />}
            {activeTab === 'inertia'     && <TabInertia runId={selectedRunId} />}
            {activeTab === 'statistik'   && <TabStatistik summary={summary} />}
            {activeTab === 'tabel'       && <TabTabel runId={selectedRunId} />}
          </div>
        </div>
      )}

      {isAdmin && selectedAnalysisId && (
        <AccessModal
          analysisId={selectedAnalysisId}
          open={accessModalOpen}
          onClose={() => setAccessModalOpen(false)}
        />
      )}

      {selectedRunId && (
        <ExportSchoolModal
          runId={selectedRunId}
          format={exportModalFormat}
          open={!!exportModalFormat}
          exporting={exporting}
          onClose={() => { if (!exporting) setExportModalFormat(null) }}
          onConfirm={handleConfirmExport}
        />
      )}
    </div>
  )
}
