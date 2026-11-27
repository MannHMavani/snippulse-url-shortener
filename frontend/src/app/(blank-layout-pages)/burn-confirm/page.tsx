import { Suspense } from 'react'

import BurnConfirmView from '@/views/BurnConfirmView'

export const metadata = {
  title: 'One-Time Link Confirmation | SnipPulse',
  description: 'This one-time link will self-destruct once viewed.'
}

export default function BurnConfirmPage() {
  return (
    <Suspense fallback={null}>
      <BurnConfirmView />
    </Suspense>
  )
}
