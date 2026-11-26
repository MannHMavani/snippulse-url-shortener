import Box from '@mui/material/Box'
import Typography from '@mui/material/Typography'

import themeConfig from '@configs/themeConfig'

export default function Footer() {
  return (
    <Box
      component='footer'
      className='px-6 py-4 text-center'
      sx={{
        borderTop: '1px solid',
        borderColor: 'divider',
        bgcolor: 'background.paper',
        color: 'text.secondary'
      }}
    >
      <Typography variant='caption' color='text.secondary'>
        {themeConfig.appName} — Fast, security-hardened short links & privacy-safe analytics
      </Typography>
    </Box>
  )
}
