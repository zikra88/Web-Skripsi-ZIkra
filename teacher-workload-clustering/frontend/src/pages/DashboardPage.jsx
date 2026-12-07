/**
 * Dashboard page — stat cards, cluster chart, recent activity, info panel.
 * All data fetched from backend; empty states shown when no analysis exists.
 */
import React, { useState, useEffect, useCallback } from 'react'
import { Link } from 'react-router-dom'
import {
  Users, BarChart2, TrendingUp, ClipboardList,
  RefreshCw, ArrowRight, AlertCircle, CheckCircle,
  Clock, XCircle, Loader2, DatabaseZap, Trash2,
} from 'lucide-react'
import {
  PieChart, Pie, Cell, Tooltip, ResponsiveContainer,
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Legend,
} from 'recharts'
import { clsx } from 'clsx'
import { dashboardService } from '../services/dashboardService'
import { preprocessingService } from '../services/preprocessingService'
import { Button, Modal } from '../components/ui'
import { useAuth } from '../hooks/useAuth'

// ─── Colour palette for clusters ────────────────────────────────────────────
const CLUSTER_COLORS = ['#406D5A', '#84B39A', '#F7DA88', '#24342E', '#C3D0C9', '#6BA38A', '#E8C95A']

// ─── Status badge ────────────────────────────────────────────────────────────
function StatusBadge({ status }) {
  const map = {
    completed: { label: 'Selesai',  icon: CheckCircle, cls: 'text-green-700 bg-green-50 border-green-200' },
    running:   { label: 'Berjalan', icon: Loader2,     cls: 'text-blue-700 bg-blue-50 border-blue-200' },
    pending:   { label: 'Menunggu', icon: Clock,       cls: 'text-yellow-700 bg-yellow-50 border-yellow-200' },
    failed:    { label: 'Gagal',    icon: XCircle,     cls: 'text-red-700 bg-red-50 border-red-200' },
  }
  const { label, icon: Icon, cls } = map[status] || map.pending
  return (
    <span className={clsx('inline-flex items-center gap-1 px-2 py-0.5 rounded-full border text-xs font-medium', cls)}>
      <Icon className="h-3 w-3" />
      {label}
    </span>
  )
}

// ─── Stat card ───────────────────────────────────────────────────────────────
function StatCard({ icon: Icon, label, value, sub, iconBg, loading }) {
  return (
    <div className="rounded-xl border border-border bg-white shadow-sm p-5 flex items-start gap-4">
      <div className={clsx('h-11 w-11 rounded-xl flex items-center justify-center flex-shrink-0', iconBg)}>
        <Icon className="h-5 w-5 text-white" />
      </div>
      <div className="min-w-0">
        <p className="text-xs text-secondary font-medium uppercase tracking-wide">{label}</p>
        {loading ? (
          <div className="h-7 w-16 bg-border rounded animate-pulse mt-1" />
        ) : (
          <p className="text-2xl font-bold text-primary-dark mt-0.5">
            {value !== null && value !== undefined ? value : '—'}
          </p>
        )}
        {sub && <p className="text-xs text-secondary mt-0.5">{sub}</p>}
      </div>
    </div>
  )
}

// ─── Custom donut label ───────────────────────────────────────────────────────
const renderCustomLabel = ({ cx, cy, midAngle, innerRadius, outerRadius, percent }) => {
  if (percent < 0.05) return null
  const RADIAN = Math.PI / 180
  const radius = innerRadius + (outerRadius - innerRadius) * 0.5
  const x = cx + radius * Math.cos(-midAngle * RADIAN)
  const y = cy + radius * Math.sin(-midAngle * RADIAN)
  return (
    <text x={x} y={y} fill="white" textAnchor="middle" dominantBaseline="central" fontSize={12} fontWeight={600}>
      {`${(percent * 100).toFixed(0)}%`}
    </text>
  )
}

// ─── Empty state ─────────────────────────────────────────────────────────────
function EmptyState({ title, desc, action }) {
  return (
    <div className="flex flex-col items-center justify-center py-14 gap-3 text-center">
      <div className="h-14 w-14 rounded-2xl flex items-center justify-center" style={{ backgroundColor: '#F0F4F2' }}>
        <DatabaseZap className="h-7 w-7" style={{ color: '#84B39A' }} />
      </div>
      <p className="font-semibold text-primary-dark">{title}</p>
      <p className="text-sm text-secondary max-w-xs">{desc}</p>
      {action}
    </div>
  )
}

// ─── Main Dashboard ───────────────────────────────────────────────────────────
export default function DashboardPage() {
  const { isAdmin } = useAuth()
  const [summary, setSummary]           = useState(null)
  const [distribution, setDistribution] = useState(null)
  const [activities, setActivities]     = useState(null)
  const [loadingSummary, setLoadSummary]      = useState(true)
  const [loadingDist, setLoadDist]            = useState(true)
  const [loadingAct, setLoadAct]              = useState(true)
  const [error, setError]                     = useState('')

  const fetchAll = useCallback(async () => {
    setLoadSummary(true); setLoadDist(true); setLoadAct(true)
    setError('')
    try {
      const [sRes, dRes, aRes] = await Promise.all([
        dashboardService.getSummary(),
        dashboardService.getClusterDistribution(),
        dashboardService.getRecentActivities(8),
      ])
      setSummary(sRes.data)
      setDistribution(dRes.data)
      setActivities(aRes.data)
    } catch (e) {
      setError('Gagal memuat data dashboard. Pastikan backend berjalan.')
    } finally {
      setLoadSummary(false); setLoadDist(false); setLoadAct(false)
    }
  }, [])

  useEffect(() => { fetchAll() }, [fetchAll])

  const [deleteTarget, setDeleteTarget] = useState(null)
  const [deleting, setDeleting] = useState(false)

  const handleConfirmDelete = async () => {
    if (!deleteTarget) return
    setDeleting(true)
    try {
      await preprocessingService.deleteAnalysis(deleteTarget.id)
      setDeleteTarget(null)
      fetchAll()
    } catch {
      setError('Gagal menghapus aktivitas analisis.')
    } finally {
      setDeleting(false)
    }
  }

  const hasDistribution = distribution?.distribution?.length > 0
  const hasActivities   = activities?.activities?.length > 0
  const latest          = summary?.latest_analysis

  return (
    <div className="space-y-6">
      {/* ── Page header ── */}
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-xl font-bold text-primary-dark">Dashboard</h2>
          <p className="text-sm text-secondary mt-0.5">
            Ringkasan hasil analisis K-Means clustering beban kerja guru.
          </p>
        </div>
        <button
          onClick={fetchAll}
          className="flex items-center gap-2 px-3 py-2 rounded-lg border border-border text-sm text-secondary hover:bg-surface hover:text-primary-dark transition-colors"
        >
          <RefreshCw className="h-4 w-4" />
          Refresh
        </button>
      </div>

      {error && (
        <div className="rounded-xl border border-red-200 bg-red-50 px-4 py-3 flex items-start gap-3">
          <AlertCircle className="h-5 w-5 text-red-500 flex-shrink-0 mt-0.5" />
          <p className="text-sm text-red-700">{error}</p>
        </div>
      )}

      {/* ── Stat cards ── */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <StatCard
          icon={Users}
          label="Total Guru Dianalisis"
          value={summary?.total_teachers}
          sub="dari analisis terbaru"
          iconBg="bg-primary"
          loading={loadingSummary}
        />
        <StatCard
          icon={BarChart2}
          label="Jumlah Cluster"
          value={summary?.total_clusters}
          sub="K-Means optimal"
          iconBg="bg-secondary"
          loading={loadingSummary}
        />
        <StatCard
          icon={TrendingUp}
          label="Silhouette Score"
          value={
            summary?.silhouette_score !== null && summary?.silhouette_score !== undefined
              ? summary.silhouette_score.toFixed(4)
              : null
          }
          sub={
            <Link to="/evaluation" className="inline-flex items-center gap-1 text-primary hover:underline">
              {summary?.silhouette_score != null ? 'Lihat detail evaluasi' : 'Belum dievaluasi'}
              <ArrowRight className="h-3 w-3" />
            </Link>
          }
          iconBg="bg-primary-dark"
          loading={loadingSummary}
        />
        <StatCard
          icon={ClipboardList}
          label="Total Analisis"
          value={summary?.total_analyses}
          sub={isAdmin ? 'seluruh sistem' : 'yang dapat diakses'}
          iconBg="bg-accent"
          loading={loadingSummary}
        />
      </div>

      {/* ── Middle row: Chart + Info panel ── */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Donut / Bar chart */}
        <div className="lg:col-span-2 rounded-xl border border-border bg-white shadow-sm p-6">
          <div className="flex items-center justify-between mb-5">
            <div>
              <h3 className="font-semibold text-primary-dark">Distribusi Cluster</h3>
              <p className="text-xs text-secondary mt-0.5">
                {distribution?.analysis_name ? `Analisis: ${distribution.analysis_name}` : 'Belum ada analisis selesai'}
              </p>
            </div>
          </div>

          {loadingDist ? (
            <div className="h-56 flex items-center justify-center">
              <Loader2 className="h-8 w-8 animate-spin text-secondary" />
            </div>
          ) : !hasDistribution ? (
            <EmptyState
              title="Belum ada data cluster"
              desc="Jalankan analisis K-Means terlebih dahulu untuk melihat distribusi cluster."
              action={
                isAdmin ? (
                  <Link
                    to="/upload"
                    className="inline-flex items-center gap-1.5 text-sm font-medium px-4 py-2 rounded-lg text-white transition-colors"
                    style={{ backgroundColor: '#406D5A' }}
                  >
                    Upload Dataset <ArrowRight className="h-4 w-4" />
                  </Link>
                ) : null
              }
            />
          ) : (
            <div className="flex flex-col sm:flex-row items-center gap-6">
              {/* Donut */}
              <div className="w-full sm:w-1/2 h-52">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie
                      data={distribution.distribution}
                      dataKey="count"
                      nameKey="label"
                      cx="50%"
                      cy="50%"
                      innerRadius="52%"
                      outerRadius="78%"
                      labelLine={false}
                      label={renderCustomLabel}
                    >
                      {distribution.distribution.map((_, i) => (
                        <Cell key={i} fill={CLUSTER_COLORS[i % CLUSTER_COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip
                      formatter={(val, name) => [`${val} guru`, name]}
                      contentStyle={{ borderRadius: 8, fontSize: 12 }}
                    />
                  </PieChart>
                </ResponsiveContainer>
              </div>

              {/* Legend table */}
              <div className="w-full sm:w-1/2 space-y-2">
                {distribution.distribution.map((item, i) => (
                  <div key={i} className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 min-w-0">
                      <span
                        className="h-3 w-3 rounded-sm flex-shrink-0"
                        style={{ backgroundColor: CLUSTER_COLORS[i % CLUSTER_COLORS.length] }}
                      />
                      <span className="text-sm text-primary-dark truncate">{item.label}</span>
                    </div>
                    <div className="flex items-center gap-3 flex-shrink-0">
                      <span className="text-sm font-semibold text-primary-dark">{item.count} guru</span>
                      <span className="text-xs text-secondary w-10 text-right">
                        {typeof item.pct === 'number' ? `${item.pct.toFixed(1)}%` : ''}
                      </span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>

        {/* Info: selected analysis */}
        <div className="rounded-xl border border-border bg-white shadow-sm p-6">
          <h3 className="font-semibold text-primary-dark mb-4">Analisis Terpilih</h3>
          {loadingSummary ? (
            <div className="space-y-3">
              {[...Array(5)].map((_, i) => (
                <div key={i} className="h-4 bg-border rounded animate-pulse" />
              ))}
            </div>
          ) : !latest ? (
            <EmptyState
              title="Belum ada analisis"
              desc="Belum terdapat analisis yang selesai untuk ditampilkan."
            />
          ) : (
            <dl className="space-y-3">
              {[
                { label: 'Nama Analisis', val: latest.name },
                { label: 'Dataset', val: latest.dataset_name },
                {
                  label: 'Tanggal',
                  val: latest.created_at
                    ? new Date(latest.created_at).toLocaleDateString('id-ID', {
                        day: '2-digit', month: 'long', year: 'numeric',
                      })
                    : '—',
                },
                { label: 'Jumlah Data', val: latest.row_count ? `${latest.row_count} guru` : '—' },
                { label: 'Jumlah Cluster', val: latest.n_clusters ?? '—' },
              ].map(({ label, val }) => (
                <div key={label}>
                  <dt className="text-xs text-secondary">{label}</dt>
                  <dd className="text-sm font-medium text-primary-dark mt-0.5 break-words">{val}</dd>
                </div>
              ))}
            </dl>
          )}
        </div>
      </div>

      {/* ── Recent activities ── */}
      <div className="rounded-xl border border-border bg-white shadow-sm">
        <div className="flex items-center justify-between px-6 py-4 border-b border-border">
          <div>
            <h3 className="font-semibold text-primary-dark">Aktivitas Analisis Terbaru</h3>
            <p className="text-xs text-secondary mt-0.5">
              {isAdmin ? 'Semua analisis pada sistem' : 'Analisis yang dapat Anda akses'}
            </p>
          </div>
          <Link
            to="/clustering"
            className="flex items-center gap-1 text-xs font-medium hover:underline"
            style={{ color: '#406D5A' }}
          >
            Lihat semua <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>

        {loadingAct ? (
          <div className="p-6 space-y-3">
            {[...Array(4)].map((_, i) => (
              <div key={i} className="h-10 bg-border/50 rounded-lg animate-pulse" />
            ))}
          </div>
        ) : !hasActivities ? (
          <EmptyState
            title="Belum ada aktivitas analisis"
            desc="Riwayat analisis K-Means akan ditampilkan di sini setelah analisis pertama dijalankan."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-sm">
              <thead>
                <tr className="border-b border-border bg-surface/60">
                  {['Nama Analisis', 'Dataset', 'Tanggal', 'Data Guru', 'Status', 'Silhouette', ...(isAdmin ? ['Aksi'] : [])].map((h) => (
                    <th key={h} className="px-4 py-3 text-left text-xs font-semibold text-secondary uppercase tracking-wide whitespace-nowrap">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {activities.activities.map((a, i) => (
                  <tr key={a.id} className={clsx('border-b border-border/60 hover:bg-surface/40 transition-colors', i % 2 === 1 && 'bg-surface/20')}>
                    <td className="px-4 py-3 font-medium text-primary-dark whitespace-nowrap max-w-[180px] truncate">
                      {a.name}
                    </td>
                    <td className="px-4 py-3 text-secondary whitespace-nowrap max-w-[150px] truncate">
                      {a.dataset_name || '—'}
                    </td>
                    <td className="px-4 py-3 text-secondary whitespace-nowrap">
                      {a.created_at
                        ? new Date(a.created_at).toLocaleDateString('id-ID', { day: '2-digit', month: 'short', year: 'numeric' })
                        : '—'}
                    </td>
                    <td className="px-4 py-3 text-primary-dark">
                      {a.dataset_row_count ?? '—'}
                    </td>
                    <td className="px-4 py-3">
                      <StatusBadge status={a.status} />
                    </td>
                    <td className="px-4 py-3 font-mono text-primary-dark">
                      {a.silhouette_score !== null && a.silhouette_score !== undefined
                        ? a.silhouette_score.toFixed(4)
                        : '—'}
                    </td>
                    {isAdmin && (
                      <td className="px-4 py-3">
                        <button
                          onClick={() => setDeleteTarget(a)}
                          title="Hapus aktivitas analisis"
                          className="p-1.5 rounded-lg text-red-400 hover:bg-red-50 hover:text-red-600 transition-colors"
                        >
                          <Trash2 className="h-4 w-4" />
                        </button>
                      </td>
                    )}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      {/* Modal konfirmasi hapus analisis */}
      <Modal
        open={!!deleteTarget}
        onClose={() => { if (!deleting) setDeleteTarget(null) }}
        title="Hapus Aktivitas Analisis"
        maxWidth="max-w-md"
      >
        <div className="space-y-4">
          <p className="text-sm text-primary-dark">
            Apakah Anda yakin ingin menghapus analisis{' '}
            <strong>{deleteTarget?.name}</strong>?
          </p>
          <p className="text-xs text-secondary">
            Menghapus analisis ini juga akan menghapus seluruh tahapan preprocessing,
            riwayat clustering, hasil evaluasi silhouette, dan akses pengguna terkait.
          </p>
          <div className="flex justify-end gap-2 pt-2 border-t border-border">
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
              onClick={handleConfirmDelete}
            >
              Hapus
            </Button>
          </div>
        </div>
      </Modal>
    </div>
  )
}
