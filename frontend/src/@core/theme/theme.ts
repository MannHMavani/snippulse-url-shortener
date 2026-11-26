import { createTheme } from '@mui/material/styles'
import type { Theme } from '@mui/material/styles'

import { getAppPalette } from '@core/theme/palette'

export function buildAppTheme(mode: 'light' | 'dark'): Theme {
  const isDark = mode === 'dark'
  const hairline = isDark ? '#2C2B28' : '#E4E1DA'
  const subtleSurface = isDark ? '#201F1D' : '#F4F1EA'

  return createTheme({
    palette: getAppPalette(mode),
    shape: {
      borderRadius: 12
    },
    typography: {
      fontFamily: '"Inter", "Plus Jakarta Sans", system-ui, -apple-system, sans-serif',
      h1: { fontWeight: 800, letterSpacing: '-0.03em' },
      h2: { fontWeight: 700, letterSpacing: '-0.025em' },
      h3: { fontWeight: 700, letterSpacing: '-0.02em' },
      h4: { fontWeight: 700, letterSpacing: '-0.015em' },
      h5: { fontWeight: 600 },
      h6: { fontWeight: 600 },
      button: { textTransform: 'none', fontWeight: 600, letterSpacing: '-0.01em' }
    },
    components: {
      MuiButton: {
        styleOverrides: {
          root: {
            borderRadius: 10,
            boxShadow: 'none',
            transition: 'all 150ms cubic-bezier(0.22, 1, 0.36, 1)',
            '&:hover': {
              boxShadow: 'none'
            }
          },
          outlined: {
            borderColor: hairline
          }
        }
      },
      MuiCard: {
        styleOverrides: {
          root: {
            borderRadius: 16,
            border: `1px solid ${hairline}`,
            boxShadow: isDark
              ? '0 1px 2px 0 rgba(0, 0, 0, 0.4)'
              : '0 1px 2px 0 rgba(20, 20, 19, 0.04)'
          }
        }
      },
      MuiPaper: {
        styleOverrides: {
          root: {
            backgroundImage: 'none'
          }
        }
      },
      MuiOutlinedInput: {
        styleOverrides: {
          root: {
            borderRadius: 10,
            backgroundColor: isDark ? '#141413' : '#FFFFFF',
            '& .MuiOutlinedInput-notchedOutline': {
              borderColor: hairline
            },
            '&:hover .MuiOutlinedInput-notchedOutline': {
              borderColor: isDark ? '#44403C' : '#C7C2B8'
            }
          }
        }
      },
      MuiTableHead: {
        styleOverrides: {
          root: {
            backgroundColor: subtleSurface
          }
        }
      },
      MuiTableCell: {
        styleOverrides: {
          root: {
            borderBottomColor: hairline
          }
        }
      },
      MuiChip: {
        styleOverrides: {
          outlined: {
            borderColor: hairline
          }
        }
      },
      MuiDialog: {
        styleOverrides: {
          paper: {
            borderRadius: 16,
            border: `1px solid ${hairline}`
          }
        }
      },
      MuiMenu: {
        styleOverrides: {
          paper: {
            borderRadius: 12,
            border: `1px solid ${hairline}`
          }
        }
      },
      MuiTextField: {
        defaultProps: {
          size: 'small'
        }
      }
    }
  })
}

export const appTheme = buildAppTheme('light')
