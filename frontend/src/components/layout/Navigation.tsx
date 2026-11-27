'use client'

import Link from 'next/link'
import { usePathname } from 'next/navigation'

import { Icon } from '@iconify/react/offline'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import List from '@mui/material/List'
import ListItemButton from '@mui/material/ListItemButton'
import ListItemIcon from '@mui/material/ListItemIcon'
import ListItemText from '@mui/material/ListItemText'
import Typography from '@mui/material/Typography'

import { useAuth } from '@/hooks/useAuth'
import { maskEmail } from '@/utils/formatters'
import GoogleAuthButton from '@components/auth/GoogleAuthButton'
import { navigationItems } from '@configs/navigationConfig'
import themeConfig from '@configs/themeConfig'

interface NavigationProps {
  onNavigate?: () => void
}

export default function Navigation({ onNavigate }: NavigationProps) {
  const pathname = usePathname()
  const { user, isAuthenticated, logout } = useAuth()

  const visibleItems = navigationItems.filter(item => {
    if (item.requiresAuth && !isAuthenticated) return false
    if (item.requiresAdmin && !user?.is_admin) return false
    return true
  })
  const matchingHrefs = visibleItems
    .filter(item =>
      item.href === '/'
        ? pathname === '/'
        : pathname === item.href || pathname.startsWith(`${item.href}/`)
    )
    .map(item => item.href)
  const activeHref = matchingHrefs.sort((a, b) => b.length - a.length)[0] ?? null

  return (
    <Box className='flex h-full flex-col justify-between' sx={{ color: 'text.primary' }}>
      <Box>
        <Box
          component={Link}
          href='/'
          onClick={onNavigate}
          className='flex h-[65px] items-center gap-2.5 px-5 no-underline'
          sx={{
            borderBottom: '1px solid',
            borderColor: 'divider',
            color: 'text.primary'
          }}
        >
          <Box
            className='flex h-9 w-9 items-center justify-center rounded-xl text-white'
            sx={{ bgcolor: 'primary.main' }}
          >
            <Icon icon='tabler:link' width={20} />
          </Box>
          <Box>
            <Typography variant='subtitle1' fontWeight={700} color='text.primary' lineHeight={1.2}>
              {themeConfig.appName}
            </Typography>
            <Typography variant='caption' color='text.secondary'>
              Link Workspace
            </Typography>
          </Box>
        </Box>

        <List disablePadding className='flex flex-col gap-1 p-4'>
          {visibleItems.map(item => {
            const active = item.href === activeHref
            return (
              <ListItemButton
                key={item.href}
                component={Link}
                href={item.href}
                onClick={onNavigate}
                selected={active}
                sx={{
                  borderRadius: 2.5,
                  color: 'text.primary',
                  '& .MuiListItemIcon-root': { color: 'text.secondary' },
                  '&.Mui-selected': {
                    bgcolor: 'primary.main',
                    color: 'primary.contrastText',
                    '&:hover': { bgcolor: 'primary.dark' },
                    '& .MuiListItemIcon-root': { color: 'primary.contrastText' }
                  }
                }}
              >
                <ListItemIcon sx={{ minWidth: 36 }}>
                  <Icon icon={item.icon} width={20} />
                </ListItemIcon>
                <ListItemText
                  primary={item.label}
                  primaryTypographyProps={{ fontSize: 14, fontWeight: active ? 600 : 500 }}
                />
              </ListItemButton>
            )
          })}
        </List>
      </Box>

      {user ? (
        <Box
          className='m-4 flex flex-col gap-2.5 rounded-xl p-3'
          sx={{
            border: '1px solid',
            borderColor: 'divider',
            bgcolor: 'background.default'
          }}
        >
          <Box>
            <Typography variant='caption' color='text.secondary' display='block'>
              Signed in as
            </Typography>
            <Typography variant='body2' fontWeight={600} color='text.primary' noWrap>
              {maskEmail(user.email)}
            </Typography>
          </Box>
          <Button
            variant='outlined'
            color='inherit'
            size='small'
            fullWidth
            onClick={() => {
              onNavigate?.()
              void logout()
            }}
            startIcon={<Icon icon='tabler:logout' width={16} />}
            sx={{ display: { xs: 'inline-flex', sm: 'none' } }}
          >
            Sign out
          </Button>
        </Box>
      ) : (
        <Box
          className='m-4 flex flex-col gap-2 rounded-xl p-3'
          sx={{
            display: { xs: 'flex', sm: 'none' },
            border: '1px solid',
            borderColor: 'divider',
            bgcolor: 'background.default'
          }}
        >
          <GoogleAuthButton
            layout='inline'
            size='small'
            nextPath='/dashboard'
            testId='drawer-google-oauth-button'
          />
          <Button
            component={Link}
            href='/login'
            onClick={onNavigate}
            variant='outlined'
            color='inherit'
            size='small'
            fullWidth
          >
            Sign in
          </Button>
          <Button
            component={Link}
            href='/register'
            onClick={onNavigate}
            variant='contained'
            size='small'
            fullWidth
          >
            Create Account
          </Button>
        </Box>
      )}
    </Box>
  )
}
