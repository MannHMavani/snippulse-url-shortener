export interface NavItem {
  label: string
  href: string
  icon: string
  requiresAuth?: boolean
  requiresAdmin?: boolean
}

export const navigationItems: NavItem[] = [
  {
    label: 'Shorten Link',
    href: '/',
    icon: 'tabler:link-plus'
  },
  {
    label: 'Dashboard',
    href: '/dashboard',
    icon: 'tabler:layout-dashboard',
    requiresAuth: true
  },
  {
    label: 'Campaigns',
    href: '/dashboard/campaigns',
    icon: 'tabler:tags',
    requiresAuth: true
  },
  {
    label: 'Custom Domains',
    href: '/dashboard/domains',
    icon: 'tabler:world-www',
    requiresAuth: true
  },
  {
    label: 'Live Clicks',
    href: '/dashboard/live',
    icon: 'tabler:radar',
    requiresAuth: true
  },
  {
    label: 'Moderation',
    href: '/dashboard/admin',
    icon: 'tabler:shield-check',
    requiresAuth: true,
    requiresAdmin: true
  },
  {
    label: 'Security & API Keys',
    href: '/dashboard/settings',
    icon: 'tabler:settings',
    requiresAuth: true
  },
  {
    label: 'Report Abuse',
    href: '/report',
    icon: 'tabler:flag'
  }
]
