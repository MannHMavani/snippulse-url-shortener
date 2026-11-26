import React from 'react'

import AdminModerationView from '@menu/components/admin/AdminModerationView'

export const metadata = {
  title: 'Moderation Console',
  description: 'Administrator abuse triage and domain blocklist management console.'
}

export default function AdminModerationPage() {
  return <AdminModerationView />
}
