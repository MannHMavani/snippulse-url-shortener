import axios from 'axios'
import type { AxiosError, AxiosRequestConfig, InternalAxiosRequestConfig } from 'axios'

import { clearInMemoryCsrfToken, getCsrfToken, setInMemoryCsrfToken } from '@/utils/tokenactions'

const STATE_CHANGING_METHODS = new Set(['post', 'patch', 'put', 'delete'])

interface RetryableConfig extends InternalAxiosRequestConfig {
  _retry?: boolean
}

const api = axios.create({
  baseURL: '/api/v1',
  withCredentials: true,
  timeout: 15000,
  headers: {
    'Content-Type': 'application/json'
  }
})

let csrfPromise: Promise<string | null> | null = null
let refreshPromise: Promise<boolean> | null = null

async function ensureCsrfToken(): Promise<string | null> {
  const existing = getCsrfToken()
  if (existing) return existing

  if (!csrfPromise) {
    csrfPromise = axios
      .get('/api/v1/auth/csrf', { withCredentials: true, timeout: 10000 })
      .then(res => {
        const token = res.data?.data?.csrf_token ?? null
        setInMemoryCsrfToken(token)
        return token
      })
      .catch(() => null)
      .finally(() => {
        csrfPromise = null
      })
  }

  return csrfPromise
}

async function performSingleFlightRefresh(): Promise<boolean> {
  if (!refreshPromise) {
    refreshPromise = (async () => {
      try {
        const csrfToken = await ensureCsrfToken()
        await axios.post(
          '/api/v1/auth/refresh',
          {},
          {
            withCredentials: true,
            timeout: 10000,
            headers: csrfToken ? { 'X-CSRF-Token': csrfToken } : undefined
          }
        )
        return true
      } catch {
        clearInMemoryCsrfToken()
        return false
      } finally {
        refreshPromise = null
      }
    })()
  }

  return refreshPromise
}

api.interceptors.request.use(async config => {
  const method = (config.method || 'get').toLowerCase()
  if (STATE_CHANGING_METHODS.has(method)) {
    const csrfToken = await ensureCsrfToken()
    if (csrfToken) {
      config.headers.set('X-CSRF-Token', csrfToken)
    }
  }
  return config
})

api.interceptors.response.use(
  response => response,
  async (error: AxiosError<{ message?: string }>) => {
    const status = error.response?.status
    const originalConfig = error.config as RetryableConfig | undefined
    const requestUrl = originalConfig?.url || ''

    const skipRefresh =
      requestUrl.includes('/auth/login') ||
      requestUrl.includes('/auth/register') ||
      requestUrl.includes('/auth/refresh') ||
      requestUrl.includes('/auth/logout') ||
      requestUrl.includes('/auth/me')

    if (status === 401 && originalConfig && !originalConfig._retry && !skipRefresh) {
      originalConfig._retry = true
      const refreshed = await performSingleFlightRefresh()
      if (refreshed) {
        const csrfToken = getCsrfToken()
        if (csrfToken) {
          originalConfig.headers.set('X-CSRF-Token', csrfToken)
        }
        return api(originalConfig as AxiosRequestConfig)
      }
    }

    // Mask all 5xx errors so backend/database details are never surfaced to users.
    if (status && status >= 500 && error.response?.data) {
      error.response.data.message = 'An unexpected server error occurred. Please try again later.'
    }

    return Promise.reject(error)
  }
)

export function extractApiErrorMessage(error: unknown, fallback = 'Request failed.'): string {
  if (axios.isAxiosError(error)) {
    const status = error.response?.status
    if (status && status >= 500) {
      return 'An unexpected server error occurred. Please try again later.'
    }
    const data = error.response?.data as
      | { message?: string; data?: { errors?: Array<{ message?: string }> } }
      | undefined
    const firstFieldMsg = data?.data?.errors?.[0]?.message
    if (firstFieldMsg) return firstFieldMsg
    if (data?.message) return data.message
  }
  if (error instanceof Error && error.message) {
    return error.message
  }
  return fallback
}

export default api
