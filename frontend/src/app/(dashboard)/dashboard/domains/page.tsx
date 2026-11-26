import type { Metadata } from 'next'

import CustomDomainsView from '@menu/components/domains/CustomDomainsView'

export const metadata: Metadata = {
  title: 'Custom Domains — SnipPulse',
  description: 'Manage branded custom domains and DNS configuration for your short links.'
}

export default function CustomDomainsPage() {
  return <CustomDomainsView />
}
