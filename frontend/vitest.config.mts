import path from 'node:path'

import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    globals: true,
    include: ['tests/unit/**/*.test.{ts,tsx}']
  },
  resolve: {
    alias: {
      '@': path.resolve(import.meta.dirname, 'src'),
      '@core': path.resolve(import.meta.dirname, 'src/@core'),
      '@layouts': path.resolve(import.meta.dirname, 'src/@layouts'),
      '@menu': path.resolve(import.meta.dirname, 'src/@menu'),
      '@components': path.resolve(import.meta.dirname, 'src/components'),
      '@configs': path.resolve(import.meta.dirname, 'src/configs'),
      '@views': path.resolve(import.meta.dirname, 'src/views')
    }
  }
})
