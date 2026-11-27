'use client'

import { useState } from 'react'

import Link from 'next/link'

import { Icon } from '@iconify/react/offline'
import AppBar from '@mui/material/AppBar'
import Box from '@mui/material/Box'
import Button from '@mui/material/Button'
import Chip from '@mui/material/Chip'
import Drawer from '@mui/material/Drawer'
import IconButton from '@mui/material/IconButton'
import Toolbar from '@mui/material/Toolbar'
import Tooltip from '@mui/material/Tooltip'
import Typography from '@mui/material/Typography'

import { useAuth } from '@/hooks/useAuth'
import { maskEmail } from '@/utils/formatters'
import GoogleAuthButton from '@components/auth/GoogleAuthButton'
import Navigation from '@components/layout/Navigation'
import ThemeSwitcher from '@components/layout/ThemeSwitcher'
import themeConfig from '@configs/themeConfig'

interface NavbarProps {
  onOpenMenu?: () => void
  showBrand?: boolean
}

export default function Navbar({ onOpenMenu, showBrand = false }: NavbarProps) {
  const { user, isAuthenticated, logout } = useAuth()
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false)

  const handleOpenMenu = () => {
    if (onOpenMenu) {
      onOpenMenu()
    } else {
      setMobileMenuOpen(true)
    }
  }

  return (
    <>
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
          className='mx-auto flex w-full max-w-7xl justify-between gap-2 px-3 sm:px-6'
          sx={{ minHeight: '64px !important' }}
        >
          <Box className='flex min-w-0 items-center gap-1.5 sm:gap-2'>
            <IconButton
              aria-label='Open navigation menu'
              onClick={handleOpenMenu}
              color='inherit'
              size='small'
              sx={{ display: onOpenMenu ? { md: 'none' } : { sm: 'none' } }}
            >
              <Icon icon='tabler:menu-2' width={22} />
            </IconButton>

            {showBrand && (
              <Link href='/' className='flex min-w-0 items-center gap-2 text-inherit no-underline sm:gap-2.5'>
                <Box
                  className='flex h-8 w-8 shrink-0 items-center justify-center rounded-xl text-white sm:h-9 sm:w-9'
                  sx={{ bgcolor: 'primary.main' }}
                >
                  <Icon icon='tabler:link' width={18} />
                </Box>
                <Typography
                  variant='h6'
                  fontWeight={700}
                  color='text.primary'
                  letterSpacing='-0.02em'
                  noWrap
                  sx={{ fontSize: { xs: '1.05rem', sm: '1.25rem' } }}
                >
                  {themeConfig.appName}
                </Typography>
              </Link>
            )}
          </Box>

          <Box className='flex shrink-0 items-center gap-1.5 sm:gap-3'>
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
                    startIcon={<Icon icon='tabler:layout-dashboard' width={16} />}
                    sx={{ px: { xs: 1.25, sm: 1.5 }, whiteSpace: 'nowrap' }}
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
                  sx={{ display: { xs: 'none', sm: 'inline-flex' } }}
                >
                  Sign out
                </Button>
                {!showBrand && (
                  <Tooltip title='Sign out'>
                    <IconButton
                      aria-label='Sign out'
                      color='inherit'
                      size='small'
                      onClick={() => void logout()}
                      sx={{ display: { xs: 'inline-flex', sm: 'none' } }}
                    >
                      <Icon icon='tabler:logout' width={19} />
                    </IconButton>
                  </Tooltip>
                )}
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
                <Button
                  component={Link}
                  href='/login'
                  variant='text'
                  color='inherit'
                  size='small'
                  sx={{ px: { xs: 1, sm: 1.5 }, whiteSpace: 'nowrap' }}
                >
                  Sign in
                </Button>
                <Button
                  component={Link}
                  href='/register'
                  variant='contained'
                  size='small'
                  sx={{ display: { xs: 'none', sm: 'inline-flex' }, whiteSpace: 'nowrap' }}
                >
                  Create Account
                </Button>
              </>
            )}
          </Box>
        </Toolbar>
      </AppBar>

      {!onOpenMenu && (
        <Drawer
          variant='temporary'
          open={mobileMenuOpen}
          onClose={() => setMobileMenuOpen(false)}
          ModalProps={{ keepMounted: true }}
          sx={{
            display: { xs: 'block', sm: 'none' },
            '& .MuiDrawer-paper': {
              width: themeConfig.sidebarWidth,
              boxSizing: 'border-box',
              bgcolor: 'background.paper',
              backgroundImage: 'none'
            }
          }}
        >
          <Navigation onNavigate={() => setMobileMenuOpen(false)} />
        </Drawer>
      )}
    </>
  )
}
