import LinkManagementView from '@menu/components/links/LinkManagementView'

export const metadata = {
  title: 'Dashboard',
  description: 'Manage your short links, click caps, and traffic analytics.'
}

export default function DashboardPage() {
  return <LinkManagementView />
}
