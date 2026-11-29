// frontend/src/services/evaluationService.js
import api from './api'

const evaluationService = {
  /**
   * List completed ClusteringRuns accessible to the current user.
   * @returns {Promise}
   */
  listAvailableRuns: () => api.get('/evaluation/available-runs'),

  /**
   * Start Silhouette Score evaluation for a clustering run. Admin only.
   * @param {number} runId
   * @returns {Promise}
   */
  calculate: (runId) => api.post(`/evaluation/runs/${runId}/calculate`),

  /**
   * Get latest evaluation record for a run (any status).
   * @param {number} runId
   * @returns {Promise}
   */
  getRunEvaluation: (runId) => api.get(`/evaluation/runs/${runId}`),

  /**
   * Full summary dict for the latest completed evaluation of a run.
   * @param {number} runId
   * @returns {Promise}
   */
  getSummary: (runId) => api.get(`/evaluation/runs/${runId}/summary`),

  /**
   * Per-cluster silhouette statistics.
   * @param {number} runId
   * @returns {Promise}
   */
  getClusterStats: (runId) => api.get(`/evaluation/runs/${runId}/cluster-statistics`),

  /**
   * Grouped + sorted silhouette data for the custom SVG plot.
   * @param {number} runId
   * @returns {Promise}
   */
  getSilhouettePlot: (runId) => api.get(`/evaluation/runs/${runId}/silhouette-plot`),

  /**
   * Paginated + searchable sample results.
   * @param {number} runId
   * @param {Object} params  page, page_size, search, cluster_filter, sort_by, sort_dir
   * @returns {Promise}
   */
  getSamples: (runId, params = {}) => {
    const q = new URLSearchParams()
    if (params.page)           q.set('page', params.page)
    if (params.page_size)      q.set('page_size', params.page_size)
    if (params.search)         q.set('search', params.search)
    if (params.cluster_filter) q.set('cluster_filter', params.cluster_filter)
    if (params.sort_by)        q.set('sort_by', params.sort_by)
    if (params.sort_dir)       q.set('sort_dir', params.sort_dir)
    return api.get(`/evaluation/runs/${runId}/samples?${q.toString()}`)
  },

  /**
   * Auto-generated interpretation text.
   * @param {number} runId
   * @returns {Promise}
   */
  getInterpretation: (runId) => api.get(`/evaluation/runs/${runId}/interpretation`),

  /**
   * List all evaluations accessible to the current user, newest first.
   * @returns {Promise}
   */
  getHistory: () => api.get('/evaluation/history'),

  /**
   * Get a specific evaluation by its own ID.
   * @param {number} evalId
   * @returns {Promise}
   */
  getEvaluationById: (evalId) => api.get(`/evaluation/history/${evalId}`),

  /**
   * Export evaluation as Excel. Returns blob.
   * @param {number} evalId
   * @returns {Promise}
   */
  exportExcel: (evalId) =>
    api.get(`/evaluation/${evalId}/export/excel`, { responseType: 'blob' }),

  /**
   * Export evaluation as PDF. Returns blob.
   * @param {number} evalId
   * @returns {Promise}
   */
  exportPdf: (evalId) =>
    api.get(`/evaluation/${evalId}/export/pdf`, { responseType: 'blob' }),
}

export default evaluationService
