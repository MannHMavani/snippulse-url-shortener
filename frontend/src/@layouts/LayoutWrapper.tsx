import type { ReactNode } from 'react'

import BlankLayout from '@layouts/BlankLayout'
import VerticalLayout from '@layouts/VerticalLayout'

interface LayoutWrapperProps {
  layout: 'blank' | 'vertical'
  children: ReactNode
}

export default function LayoutWrapper({ layout, children }: LayoutWrapperProps) {
  if (layout === 'blank') {
    return <BlankLayout>{children}</BlankLayout>
  }
  return <VerticalLayout>{children}</VerticalLayout>
}
