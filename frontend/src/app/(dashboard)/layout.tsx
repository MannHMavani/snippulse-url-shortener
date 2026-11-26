import type { ReactNode } from 'react'

import VerticalLayout from '@layouts/VerticalLayout'
import RouteGuard from '@/guard/route-guard'

export default function DashboardLayout({ children }: { children: ReactNode }) {
  return (
    <RouteGuard requiredAuth={true}>
      <VerticalLayout>{children}</VerticalLayout>
    </RouteGuard>
  )
}
