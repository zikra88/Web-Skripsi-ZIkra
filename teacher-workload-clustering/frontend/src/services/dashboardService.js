/**
 * Dashboard API service.
 */
import api from './api'

export const dashboardService = {
  getSummary: () => api.get('/dashboard/summary'),
  getClusterDistribution: () => api.get('/dashboard/cluster-distribution'),
  getRecentActivities: (limit = 10) =>
    api.get('/dashboard/recent-activities', { params: { limit } }),
}
