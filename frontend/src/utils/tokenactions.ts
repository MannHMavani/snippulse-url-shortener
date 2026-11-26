// Double-submit CSRF cookie helper ONLY.
// Authentication JWTs remain strictly in HttpOnly backend cookies and are NEVER stored
// in localStorage, sessionStorage, or readable JavaScript cookies.

const CSRF_COOKIE_NAMES = ['__Host-csrf_token', 'urlshort_csrf_token']

let inMemoryCsrfToken: string | null = null

export function getCsrfToken(): string | null {
  if (typeof document !== 'undefined') {
    const cookies = document.cookie ? document.cookie.split(';') : []
    for (const rawCookie of cookies) {
      const idx = rawCookie.indexOf('=')
      if (idx === -1) continue
      const key = rawCookie.slice(0, idx).trim()
      if (CSRF_COOKIE_NAMES.includes(key)) {
        const val = decodeURIComponent(rawCookie.slice(idx + 1).trim())
        if (val) {
          inMemoryCsrfToken = val
          return val
        }
      }
    }
  }
  return inMemoryCsrfToken
}

export function setInMemoryCsrfToken(token: string | null): void {
  inMemoryCsrfToken = token
}

export function clearInMemoryCsrfToken(): void {
  inMemoryCsrfToken = null
}
