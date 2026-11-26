'use client'

import { Icon } from '@iconify/react/offline'
import Box from '@mui/material/Box'
import IconButton from '@mui/material/IconButton'
import Tooltip from '@mui/material/Tooltip'

import { useThemeMode } from '@/context/ThemeModeContext'
import type { ThemePreference } from '@/context/ThemeModeContext'

const THEME_OPTIONS: Array<{
  value: ThemePreference
  label: string
  icon: string
}> = [
  { value: 'light', label: 'Light mode', icon: 'tabler:sun' },
  { value: 'dark', label: 'Dark mode', icon: 'tabler:moon' },
  { value: 'system', label: 'System theme', icon: 'tabler:device-desktop' }
]

export default function ThemeSwitcher() {
  const { preference, setPreference } = useThemeMode()

  return (
    <Box
      role='group'
      aria-label='Theme switcher'
      data-testid='theme-switcher'
      className='inline-flex items-center rounded-xl p-0.5'
      sx={{
        border: '1px solid',
        borderColor: 'divider',
        bgcolor: theme => (theme.palette.mode === 'dark' ? '#201F1D' : '#F4F1EA')
      }}
    >
      {THEME_OPTIONS.map(option => {
        const active = preference === option.value
        return (
          <Tooltip key={option.value} title={option.label} arrow>
            <IconButton
              size='small'
              aria-label={option.label}
              aria-pressed={active}
              data-testid={`theme-option-${option.value}`}
              onClick={() => setPreference(option.value)}
              sx={{
                borderRadius: '8px',
                width: 30,
                height: 28,
                bgcolor: active ? 'background.paper' : 'transparent',
                color: active ? 'text.primary' : 'text.secondary',
                boxShadow: active ? '0 1px 2px rgba(0,0,0,0.08)' : 'none',
                '&:hover': {
                  bgcolor: active ? 'background.paper' : 'action.hover'
                }
              }}
            >
              <Icon icon={option.icon} width={16} />
            </IconButton>
          </Tooltip>
        )
      })}
    </Box>
  )
}
