/**
 * Dataset API service.
 */
import api from './api'

export const datasetService = {
  /** Validate (and temp-upload) an Excel file */
  validate: (file, sheetName = null) => {
    const form = new FormData()
    form.append('file', file)
    if (sheetName) form.append('sheet_name', sheetName)
    return api.post('/datasets/validate', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },

  /** Re-validate using a different sheet on the already-uploaded temp file */
  validateSheet: (tmpFilename, sheetName) => {
    const form = new FormData()
    form.append('tmp_filename', tmpFilename)
    form.append('sheet_name', sheetName)
    return api.post('/datasets/validate-sheet', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },

  /** Save the temp file as a permanent dataset record */
  save: ({ tmpFilename, originalFilename, sheetName, rowCount, columnCount, notes }) => {
    const form = new FormData()
    form.append('tmp_filename', tmpFilename)
    form.append('original_filename', originalFilename)
    form.append('sheet_name', sheetName)
    form.append('row_count', String(rowCount))
    form.append('column_count', String(columnCount))
    if (notes) form.append('notes', notes)
    return api.post('/datasets/save', form, {
      headers: { 'Content-Type': 'multipart/form-data' },
    })
  },

  listDatasets: () => api.get('/datasets/'),
  getDataset: (id) => api.get(`/datasets/${id}`),
  previewDataset: (id) => api.get(`/datasets/${id}/preview`),
  deleteDataset: (id) => api.delete(`/datasets/${id}`),
}
