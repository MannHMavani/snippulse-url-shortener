import ForgotPasswordView from '@/views/ForgotPasswordView'

export const metadata = {
  title: 'Forgot Password',
  description: 'Request single-use password reset instructions.'
}

export default function ForgotPasswordPage() {
  return <ForgotPasswordView />
}
