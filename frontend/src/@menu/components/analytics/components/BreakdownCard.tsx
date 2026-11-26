'use client'

import Box from '@mui/material/Box'
import Card from '@mui/material/Card'
import CardContent from '@mui/material/CardContent'
import LinearProgress from '@mui/material/LinearProgress'
import Typography from '@mui/material/Typography'

import { formatNumber } from '@/utils/formatters'
import type { BreakdownItem } from '@menu/components/analytics/types/analyticsTypes'

interface BreakdownCardProps {
  title: string
  items: BreakdownItem[]
  emptyText?: string
}

export default function BreakdownCard({
  title,
  items,
  emptyText = 'No recorded events yet.'
}: BreakdownCardProps) {
  const total = items.reduce((acc, item) => acc + item.count, 0)

  return (
    <Card className='h-full'>
      <CardContent className='p-5'>
        <Typography variant='subtitle1' fontWeight={700} className='mb-3'>
          {title}
        </Typography>

        {items.length === 0 ? (
          <Typography variant='body2' color='text.secondary'>
            {emptyText}
          </Typography>
        ) : (
          <Box className='flex flex-col gap-3'>
            {items.map(item => {
              const pct = total > 0 ? Math.round((item.count / total) * 100) : 0
              return (
                <Box key={item.label}>
                  <Box className='mb-1 flex items-center justify-between text-sm'>
                    <Typography variant='body2' fontWeight={500} noWrap className='max-w-[70%]'>
                      {item.label}
                    </Typography>
                    <Typography
                      variant='caption'
                      color='text.secondary'
                      fontWeight={600}
                      className='tabular-nums'
                    >
                      {formatNumber(item.count)} ({pct}%)
                    </Typography>
                  </Box>
                  <LinearProgress
                    variant='determinate'
                    value={pct}
                    sx={{
                      height: 6,
                      borderRadius: 3,
                      bgcolor: theme =>
                        theme.palette.mode === 'dark' ? 'rgba(255,255,255,0.08)' : '#F4F1EA'
                    }}
                  />
                </Box>
              )
            })}
          </Box>
        )}
      </CardContent>
    </Card>
  )
}
