export interface PasswordStrengthResult {
  score: 0 | 1 | 2 | 3 | 4
  label: 'Too short' | 'Weak' | 'Fair' | 'Good' | 'Strong'
  percent: number
  color: 'error' | 'warning' | 'info' | 'success'
}

export function evaluatePasswordStrength(password: string): PasswordStrengthResult {
  if (password.length === 0 || password.length < 10) {
    return { score: 0, label: 'Too short', percent: password.length > 0 ? 15 : 0, color: 'error' }
  }

  let points = 1
  if (password.length >= 14) points += 1
  const hasLower = /[a-z]/.test(password)
  const hasUpper = /[A-Z]/.test(password)
  const hasDigit = /\d/.test(password)
  const hasSymbolOrSpace = /[^a-zA-Z0-9]/.test(password)
  const varietyCount = [hasLower, hasUpper, hasDigit, hasSymbolOrSpace].filter(Boolean).length

  if (varietyCount >= 2) points += 1
  if (varietyCount >= 3 || password.length >= 18) points += 1

  if (points <= 1) {
    return { score: 1, label: 'Weak', percent: 30, color: 'error' }
  }
  if (points === 2) {
    return { score: 2, label: 'Fair', percent: 55, color: 'warning' }
  }
  if (points === 3) {
    return { score: 3, label: 'Good', percent: 80, color: 'info' }
  }
  return { score: 4, label: 'Strong', percent: 100, color: 'success' }
}
