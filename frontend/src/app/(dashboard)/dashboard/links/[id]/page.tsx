import LinkAnalyticsView from '@menu/components/analytics/LinkAnalyticsView'

interface LinkAnalyticsPageProps {
  params: { id: string }
}

export const metadata = {
  title: 'Link Analytics',
  description: 'Deep performance breakdown for your short link.'
}

export default function LinkAnalyticsPage({ params }: LinkAnalyticsPageProps) {
  const linkId = Number.parseInt(params.id, 10)
  return <LinkAnalyticsView linkId={linkId} />
}
