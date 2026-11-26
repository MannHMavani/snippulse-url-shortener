'use client'

import Link from 'next/link'

import { Icon } from '@iconify/react/offline'
import AppBar from '@mui/material/AppBar'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Chip from '@mui/material/Chip'
import IconButton from '@mui/material/IconButton'
import Toolbar from '@mui/material/Toolbar'
import Typography from '@mui/material/Typography'

import { useAuth } from '@/hooks/useAuth'
import { maskEmail } from '@/utils/formatters'
import GoogleAuthButton from '@components/auth/GoogleAuthButton'
import ThemeSwitcher from '@components/layout/ThemeSwitcher'
import themeConfig from '@configs/themeConfig'

interface NavbarProps {
  onOpenMenu?: () => void
  showBrand?: boolean
}

export default function Navbar({ onOpenMenu, showBrand = false }: NavbarProps) {
  const { user, isAuthenticated, logout } = useAuth()

  return (
    <AppBar
      position='sticky'
      color='inherit'
      elevation={0}
      sx={{
        top: 0,
        m: 0,
        p: 0,
        zIndex: theme => theme.zIndex.appBar,
        borderBottom: '1px solid',
        borderColor: 'divider',
        color: 'text.primary',
        bgcolor: theme =>
          theme.palette.mode === 'dark'
            ? 'rgba(17, 17, 16, 0.90)'
            : 'rgba(250, 249, 246, 0.92)',
        backdropFilter: 'blur(10px)'
      }}
    >
      <Toolbar
        className='mx-auto flex w-full max-w-7xl justify-between px-4 sm:px-6'
        sx={{ minHeight: '64px !important' }}
      >
        <Box className='flex items-center gap-2'>
          {onOpenMenu && (
            <IconButton
              aria-label='Open navigation menu'
              onClick={onOpenMenu}
              color='inherit'
              sx={{ display: { md: 'none' } }}
            >
              <Icon icon='tabler:menu-2' width={22} />
            </IconButton>
          )}
          {showBrand && (
            <Link href='/' className='flex items-center gap-2.5 text-inherit no-underline'>
              <Box
                className='flex h-9 w-9 items-center justify-center rounded-xl text-white'
                sx={{ bgcolor: 'primary.main' }}
              >
                <Icon icon='tabler:link' width={20} />
              </Box>
              <Typography variant='h6' fontWeight={700} color='text.primary' letterSpacing='-0.02em'>
                {themeConfig.appName}
              </Typography>
            </Link>
          )}
        </Box>

        <Box className='flex items-center gap-2 sm:gap-3'>
          <ThemeSwitcher />

          {isAuthenticated && user ? (
            <>
              <Chip
                icon={<Icon icon='tabler:user-shield' width={16} />}
                label={maskEmail(user.email)}
                variant='outlined'
                size='small'
                sx={{ display: { xs: 'none', sm: 'inline-flex' }, borderRadius: 2 }}
              />
              {showBrand && (
                <Button
                  component={Link}
                  href='/dashboard'
                  variant='contained'
                  size='small'
                  startIcon={<Icon icon='tabler:layout-dashboard' width={17} />}
                >
                  Dashboard
                </Button>
              )}
              <Button
                variant='outlined'
                color='inherit'
                size='small'
                onClick={() => void logout()}
                startIcon={<Icon icon='tabler:logout' width={17} />}
              >
                Sign out
              </Button>
            </>
          ) : (
            <>
              <Box sx={{ display: { xs: 'none', sm: 'inline-flex' } }}>
                <GoogleAuthButton
                  layout='inline'
                  size='small'
                  nextPath='/dashboard'
                  testId='navbar-google-oauth-button'
                />
              </Box>
              <Button component={Link} href='/login' variant='text' color='inherit' size='small'>
                Sign in
              </Button>
              <Button component={Link} href='/register' variant='contained' size='small'>
                Create Account
              </Button>
            </>
          )}
        </Box>
      </Toolbar>
    </AppBar>
  )
}
