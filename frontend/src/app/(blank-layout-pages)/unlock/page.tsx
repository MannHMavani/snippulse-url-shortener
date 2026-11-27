import { Suspense } from 'react'

import LinkUnlockView from '@/views/LinkUnlockView'

export const metadata = {
  title: 'Unlock Protected Link | SnipPulse',
  description: 'Enter the passphrase to access this protected short link.'
}

export default function UnlockPage() {
  return (
    <Suspense fallback={null}>
      <LinkUnlockView />
    </Suspense>
  )
}
