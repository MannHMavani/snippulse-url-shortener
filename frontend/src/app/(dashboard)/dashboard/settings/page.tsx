import AccountSettingsView from '@menu/components/settings/AccountSettingsView'

export const metadata = {
  title: 'Security & API Keys',
  description: 'Manage your account password and scoped personal API keys.'
}

export default function SettingsPage() {
  return <AccountSettingsView />
}
