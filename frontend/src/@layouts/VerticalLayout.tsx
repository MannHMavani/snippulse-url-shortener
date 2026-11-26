'use client'

import { useState } from 'react'
import type { ReactNode } from 'react'

import Box from '@mui/material/Box'
import Drawer from '@mui/material/Drawer'

import Footer from '@components/layout/Footer'
import Navbar from '@components/layout/Navbar'
import Navigation from '@components/layout/Navigation'
import themeConfig from '@configs/themeConfig'

interface VerticalLayoutProps {
  children: ReactNode
}

export default function VerticalLayout({ children }: VerticalLayoutProps) {
  const [mobileOpen, setMobileOpen] = useState(false)

  return (
    <Box
      className='flex min-h-screen'
      sx={{ bgcolor: 'background.default', color: 'text.primary' }}
    >
      {/* Desktop permanent sidebar */}
      <Box
        component='aside'
        sx={{
          width: { md: themeConfig.sidebarWidth },
          flexShrink: { md: 0 },
          display: { xs: 'none', md: 'block' }
        }}
      >
        <Box
          sx={{
            position: 'fixed',
            top: 0,
            left: 0,
            bottom: 0,
            width: themeConfig.sidebarWidth,
            borderRight: '1px solid',
            borderColor: 'divider',
            bgcolor: 'background.paper',
            color: 'text.primary'
          }}
        >
          <Navigation />
        </Box>
      </Box>

      {/* Mobile drawer */}
      <Drawer
        variant='temporary'
        open={mobileOpen}
        onClose={() => setMobileOpen(false)}
        sx={{
          display: { xs: 'block', md: 'none' },
          '& .MuiDrawer-paper': {
            width: themeConfig.sidebarWidth,
            boxSizing: 'border-box',
            bgcolor: 'background.paper',
            color: 'text.primary'
          }
        }}
      >
        <Navigation onNavigate={() => setMobileOpen(false)} />
      </Drawer>

      {/* Main content area */}
      <Box className='m-0 flex min-w-0 flex-1 flex-col p-0'>
        <Navbar onOpenMenu={() => setMobileOpen(true)} />
        <Box component='main' className='mx-auto w-full max-w-7xl flex-1 px-4 py-6 sm:px-6 lg:px-8'>
          {children}
        </Box>
        <Footer />
      </Box>
    </Box>
  )
}
