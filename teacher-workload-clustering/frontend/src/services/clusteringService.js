import api from './api'

const clusteringService = {
  listAvailableAnalyses: () => api.get('/clustering/available-analyses'),

  runClustering: (analysisId) => api.post(`/clustering/analyses/${analysisId}/run`),

  deleteRun: (runId) => api.delete(`/clustering/runs/${runId}`),

  listRuns: () => api.get('/clustering/runs'),

  getRun: (runId) => api.get(`/clustering/runs/${runId}`),

  getSummary: (runId) => api.get(`/clustering/runs/${runId}/summary`),

  getDistribution: (runId) => api.get(`/clustering/runs/${runId}/clusters`),

  getCentroids: (runId) => api.get(`/clustering/runs/${runId}/centroids`),

  getIterations: (runId) => api.get(`/clustering/runs/${runId}/iterations`),

  getInertiaTrials: (runId) => api.get(`/clustering/runs/${runId}/inertia-trials`),

  getResults: (runId, params = {}) => {
    const q = new URLSearchParams()
    if (params.page) q.set('page', params.page)
    if (params.per_page) q.set('per_page', params.per_page)
    if (params.search) q.set('search', params.search)
    if (params.cluster) q.set('cluster', params.cluster)
    if (params.school) q.set('school', params.school)
    if (params.sort_col) q.set('sort_col', params.sort_col)
    if (params.sort_dir) q.set('sort_dir', params.sort_dir)
    return api.get(`/clustering/runs/${runId}/results?${q.toString()}`)
  },

  getSchools: (runId) => api.get(`/clustering/runs/${runId}/schools`),

  exportExcel: (runId, schools = []) => {
    const q = new URLSearchParams()
    schools.forEach((s) => q.append('schools', s))
    const qs = q.toString()
    return api.get(`/clustering/runs/${runId}/export/excel${qs ? `?${qs}` : ''}`, { responseType: 'blob' })
  },

  exportPdf: (runId, schools = []) => {
    const q = new URLSearchParams()
    schools.forEach((s) => q.append('schools', s))
    const qs = q.toString()
    return api.get(`/clustering/runs/${runId}/export/pdf${qs ? `?${qs}` : ''}`, { responseType: 'blob' })
  },

  listAccess: (analysisId) => api.get(`/clustering/analyses/${analysisId}/access`),

  grantAccess: (analysisId, userId) =>
    api.post(`/clustering/analyses/${analysisId}/access`, { user_id: userId }),

  revokeAccess: (analysisId, userId) =>
    api.delete(`/clustering/analyses/${analysisId}/access/${userId}`),
}

export default clusteringService
