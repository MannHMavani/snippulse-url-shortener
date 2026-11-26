import type { ReactNode } from 'react'

import BlankLayout from '@layouts/BlankLayout'

export default function BlankPagesLayout({ children }: { children: ReactNode }) {
  return <BlankLayout>{children}</BlankLayout>
}
