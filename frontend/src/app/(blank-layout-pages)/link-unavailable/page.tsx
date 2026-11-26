import LinkUnavailableView from '@/views/LinkUnavailableView'

export const metadata = {
  title: 'Link Unavailable',
  description: 'The requested short link is paused, expired, or unavailable.'
}

export default function LinkUnavailablePage() {
  return <LinkUnavailableView />
}
