/**
 * Axios instance pre-configured for the backend API.
 */
import axios from 'axios'

const api = axios.create({
  baseURL: '/api',
  withCredentials: true,  // send HttpOnly session cookie
  headers: {
    'Content-Type': 'application/json',
  },
})

// Global response interceptor — redirect to /login on 401
api.interceptors.response.use(
  (res) => res,
  (err) => {
    if (err.response?.status === 401) {
      // Avoid redirect loop on the login page itself
      if (window.location.pathname !== '/login') {
        window.location.href = '/login'
      }
    }
    return Promise.reject(err)
  }
)

export default api
