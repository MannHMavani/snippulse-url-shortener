import type { PaletteOptions } from '@mui/material/styles'

export function getAppPalette(mode: 'light' | 'dark'): PaletteOptions {
  if (mode === 'dark') {
    return {
      mode: 'dark',
      primary: {
        main: '#818CF8',
        light: '#A5B4FC',
        dark: '#4F46E5',
        contrastText: '#0F1016'
      },
      secondary: {
        main: '#38BDF8',
        light: '#7DD3FC',
        dark: '#0284C7',
        contrastText: '#09111A'
      },
      success: {
        main: '#34D399',
        light: '#6EE7B7',
        dark: '#059669'
      },
      warning: {
        main: '#FBBF24',
        light: '#FDE68A',
        dark: '#D97706'
      },
      error: {
        main: '#F87171',
        light: '#FCA5A5',
        dark: '#DC2626'
      },
      background: {
        default: '#111110',
        paper: '#191917'
      },
      text: {
        primary: '#F4F3EE',
        secondary: '#A8A29E'
      },
      divider: '#2C2B28'
    }
  }

  return {
    mode: 'light',
    primary: {
      main: '#4F46E5',
      light: '#6366F1',
      dark: '#3730A3',
      contrastText: '#FFFFFF'
    },
    secondary: {
      main: '#0284C7',
      light: '#38BDF8',
      dark: '#0369A1',
      contrastText: '#FFFFFF'
    },
    success: {
      main: '#059669',
      light: '#34D399',
      dark: '#047857'
    },
    warning: {
      main: '#D97706',
      light: '#FBBF24',
      dark: '#B45309'
    },
    error: {
      main: '#DC2626',
      light: '#F87171',
      dark: '#B91C1C'
    },
    background: {
      default: '#FAF9F6',
      paper: '#FFFFFF'
    },
    text: {
      primary: '#141413',
      secondary: '#57534E'
    },
    divider: '#E4E1DA'
  }
}

export const appPalette = getAppPalette('light')
