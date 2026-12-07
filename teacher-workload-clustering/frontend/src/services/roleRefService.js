/**
 * Role References API service.
 */
import api from './api'

export const roleRefService = {
  list: (includeInactive = false) =>
    api.get('/role-references/', { params: { include_inactive: includeInactive } }),

  get: (id) => api.get(`/role-references/${id}`),

  create: (data) => api.post('/role-references/', data),

  update: (id, data) => api.patch(`/role-references/${id}`, data),

  delete: (id, force = false) =>
    api.delete(`/role-references/${id}`, { params: { force } }),

  bulkDelete: (ids, force = false) =>
    api.post('/role-references/bulk-delete', { ids, force }),

  /** Preview Excel import — returns valid/invalid rows without writing to DB */
  importPreview: (file) => {
    const form = new FormData()
    form.append('file', file)
    return api.post('/role-references/import-preview', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },

  /** Commit validated rows to DB */
  importConfirm: (rows, skipConflicts = true) =>
    api.post('/role-references/import-confirm', { rows, skip_conflicts: skipConflicts }),

  /** Download empty template .xlsx */
  downloadTemplate: () =>
    api.get('/role-references/template', { responseType: 'blob' }),
}
