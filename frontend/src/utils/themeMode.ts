export type ThemePreference = 'light' | 'dark' | 'system'
export type ResolvedThemeMode = 'light' | 'dark'

export const THEME_COOKIE_NAME = 'snippulse_theme'

export function parseThemePreference(raw: string | undefined | null): ThemePreference {
  if (raw === 'light' || raw === 'dark' || raw === 'system') {
    return raw
  }
  return 'system'
}
