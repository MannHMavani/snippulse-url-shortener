import PublicShortenerView from '@menu/components/shortener/PublicShortenerView'

export const metadata = {
  title: 'Fast & Secure URL Shortener',
  description: 'Shorten URLs instantly with downloadable QR codes and privacy-safe analytics.'
}

export default function HomePage() {
  return <PublicShortenerView />
}
