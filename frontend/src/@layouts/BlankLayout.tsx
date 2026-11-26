import type { ChildrenType } from '@core/types'
import Box from '@mui/material/Box'

export default function BlankLayout({ children }: ChildrenType) {
  return (
    <Box className='min-h-screen' sx={{ bgcolor: 'background.default', color: 'text.primary' }}>
      {children}
    </Box>
  )
}
