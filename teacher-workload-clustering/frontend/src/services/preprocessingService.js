/**
 * Preprocessing API client service.
 */
import api from './api'

export const preprocessingService = {
  // Datasets & Analyses
  async listDatasets() {
    const { data } = await api.get('/preprocessing/datasets')
    return data
  },

  async listAnalyses() {
    const { data } = await api.get('/preprocessing/analyses')
    return data
  },

  async createAnalysis(dataset_id, name, description = null) {
    const { data } = await api.post('/preprocessing/analyses', {
      dataset_id,
      name,
      description,
    })
    return data
  },

  async getAnalysis(analysisId) {
    const { data } = await api.get(`/preprocessing/analyses/${analysisId}`)
    return data
  },

  async deleteAnalysis(analysisId) {
    await api.delete(`/preprocessing/analyses/${analysisId}`)
  },

  async getSteps(analysisId) {
    const { data } = await api.get(`/preprocessing/analyses/${analysisId}/steps`)
    return data
  },

  // Step runners
  async runValidate(analysisId) {
    const { data } = await api.post(`/preprocessing/analyses/${analysisId}/validate`)
    return data
  },

  async runClean(analysisId, confirm_empty_jabatan = false) {
    const { data } = await api.post(`/preprocessing/analyses/${analysisId}/clean`, {
      confirm_empty_jabatan,
    })
    return data
  },

  async runNormalize(analysisId) {
    const { data } = await api.post(`/preprocessing/analyses/${analysisId}/normalize`)
    return data
  },

  async runEquivalence(analysisId) {
    const { data } = await api.post(`/preprocessing/analyses/${analysisId}/equivalence`)
    return data
  },

  async runOutlier(analysisId) {
    const { data } = await api.post(`/preprocessing/analyses/${analysisId}/outliers`)
    return data
  },

  async runTransform(analysisId) {
    const { data } = await api.post(`/preprocessing/analyses/${analysisId}/transform`)
    return data
  },

  async runStandardize(analysisId) {
    const { data } = await api.post(`/preprocessing/analyses/${analysisId}/standardize`)
    return data
  },

  // Data preview & final
  async getStepData(analysisId, step, limit = 200) {
    const { data } = await api.get(`/preprocessing/analyses/${analysisId}/step-data/${step}`, {
      params: { limit },
    })
    return data
  },

  async getFinalData(analysisId) {
    const { data } = await api.get(`/preprocessing/analyses/${analysisId}/final-data`)
    return data
  },

  // Exports
  exportExcelUrl(analysisId) {
    return `/api/preprocessing/analyses/${analysisId}/export`
  },

  exportCsvUrl(analysisId) {
    return `/api/preprocessing/analyses/${analysisId}/export-csv`
  },

  async downloadFile(url, filename) {
    const res = await api.get(url, { responseType: 'blob' })
    const blobUrl = window.URL.createObjectURL(new Blob([res.data]))
    const link = document.createElement('a')
    link.href = blobUrl
    link.setAttribute('download', filename)
    document.body.appendChild(link)
    link.click()
    link.remove()
    window.URL.revokeObjectURL(blobUrl)
  },

  // Role Aliases
  async listAliases() {
    const { data } = await api.get('/preprocessing/role-aliases')
    return data
  },

  async createAlias(alias, canonical) {
    const { data } = await api.post('/preprocessing/role-aliases', { alias, canonical })
    return data
  },

  async deleteAlias(aliasId) {
    await api.delete(`/preprocessing/role-aliases/${aliasId}`)
  },
}

export default preprocessingService
