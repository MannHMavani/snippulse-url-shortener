'use client'

import type { ReactNode } from 'react'

import Link from 'next/link'

import { Icon } from '@iconify/react/offline'
import Box from '@mui/material/Box'
import Card from '@mui/material/Card'
import CardContent from '@mui/material/CardContent'
import Typography from '@mui/material/Typography'

import ThemeSwitcher from '@components/layout/ThemeSwitcher'
import themeConfig from '@configs/themeConfig'

interface EditorialAuthShellProps {
  title: string
  subtitle: string
  children: ReactNode
  footer?: ReactNode
}

export default function EditorialAuthShell({
  title,
  subtitle,
  children,
  footer
}: EditorialAuthShellProps) {
  return (
    <Box
      className='grid min-h-screen grid-cols-1 lg:grid-cols-2'
      sx={{ bgcolor: 'background.default', color: 'text.primary' }}
    >
      {/* Left Editorial Manifesto Column */}
      <Box
        className='hidden flex-col justify-between p-10 lg:flex xl:p-14'
        sx={{
          borderRight: '1px solid',
          borderColor: 'divider',
          bgcolor: theme => (theme.palette.mode === 'dark' ? '#161614' : '#F4F1EA')
        }}
      >
        <Box className='flex items-center justify-between'>
          <Link href='/' className='inline-flex items-center gap-2.5 text-inherit no-underline'>
            <Box
              className='flex h-9 w-9 items-center justify-center rounded-xl text-white'
              sx={{ bgcolor: 'primary.main' }}
            >
              <Icon icon='tabler:link' width={20} />
            </Box>
            <Typography variant='h6' fontWeight={800} color='text.primary'>
              {themeConfig.appName}
            </Typography>
          </Link>
          <ThemeSwitcher />
        </Box>

        <Box className='my-auto max-w-lg py-10'>
          <Typography
            variant='overline'
            className='font-mono tracking-widest'
            color='primary.main'
            fontWeight={700}
          >
            LINK INFRASTRUCTURE
          </Typography>
          <Typography
            variant='h2'
            className='editorial-serif mt-2'
            color='text.primary'
            sx={{ fontSize: '2.5rem', lineHeight: 1.1 }}
          >
            Short URLs crafted with precision and restraint.
          </Typography>
          <Typography variant='body1' color='text.secondary' className='mt-4'>
            Manage branded aliases, schedule time-boxed launches, inspect privacy-safe analytics,
            and generate crisp vector QR assets from one quiet workspace.
          </Typography>

          <Box
            className='mt-8 rounded-2xl p-5'
            sx={{
              border: '1px solid',
              borderColor: 'divider',
              bgcolor: 'background.paper'
            }}
          >
            <Box className='flex items-center justify-between gap-2'>
              <span className='font-mono text-sm font-bold text-[var(--accent-text)]'>
                /spring-release
              </span>
              <span className='rounded-full border border-[var(--border-hairline)] bg-[var(--badge-emerald-bg)] px-2.5 py-0.5 text-xs font-semibold text-[var(--badge-emerald-fg)]'>
                Active
              </span>
            </Box>
            <Typography variant='caption' color='text.secondary' className='mt-1 block font-mono'>
              https://docs.example.com/releases/v2-editorial
            </Typography>
            <Box
              className='mt-4 flex items-center gap-6 pt-3 text-xs tabular-nums'
              sx={{ borderTop: '1px solid', borderColor: 'divider', color: 'text.secondary' }}
            >
              <span>
                <strong className='text-[var(--text-ink)]'>4,820</strong> clicks
              </span>
              <span>
                <strong className='text-[var(--text-ink)]'>3,412</strong> unique visitors
              </span>
              <span>
                <strong className='text-[var(--text-ink)]'>302</strong> cached
              </span>
            </Box>
          </Box>
        </Box>

        <Typography variant='caption' color='text.secondary'>
          Protected by HttpOnly JWT sessions, Argon2id hashing, CSRF guards, and HIBP checks.
        </Typography>
      </Box>

      {/* Right Interactive Form Column */}
      <Box className='flex flex-col justify-between p-4 sm:p-8'>
        <Box className='flex items-center justify-between lg:hidden'>
          <Link href='/' className='inline-flex items-center gap-2 text-inherit no-underline'>
            <Box
              className='flex h-9 w-9 items-center justify-center rounded-xl text-white'
              sx={{ bgcolor: 'primary.main' }}
            >
              <Icon icon='tabler:link' width={20} />
            </Box>
            <Typography variant='h6' fontWeight={800} color='text.primary'>
              {themeConfig.appName}
            </Typography>
          </Link>
          <ThemeSwitcher />
        </Box>

        <Box className='mx-auto my-auto w-full max-w-md py-6'>
          <Card>
            <CardContent className='p-6 sm:p-8'>
              <Box className='mb-6'>
                <Typography
                  variant='h5'
                  fontWeight={800}
                  className='editorial-serif'
                  color='text.primary'
                >
                  {title}
                </Typography>
                <Typography variant='body2' color='text.secondary' className='mt-1'>
                  {subtitle}
                </Typography>
              </Box>

              {children}

              {footer && <Box className='mt-6 text-center text-sm'>{footer}</Box>}
            </CardContent>
          </Card>
        </Box>

        <Box className='text-center lg:hidden'>
          <Typography variant='caption' color='text.secondary'>
            {themeConfig.appName}
          </Typography>
        </Box>
      </Box>
    </Box>
  )
}
