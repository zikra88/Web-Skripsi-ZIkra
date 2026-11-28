/**
 * Auth API service.
 */
import api from './api'

export const authService = {
  login: (username, password) =>
    api.post('/auth/login', { username, password }),

  logout: () => api.post('/auth/logout'),

  getMe: () => api.get('/auth/me'),
}
