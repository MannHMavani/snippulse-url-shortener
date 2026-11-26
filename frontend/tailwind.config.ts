import type { Config } from 'tailwindcss'

const config: Config = {
  darkMode: 'class',
  content: [
    './src/app/**/*.{js,ts,jsx,tsx,mdx}',
    './src/components/**/*.{js,ts,jsx,tsx,mdx}',
    './src/@core/**/*.{js,ts,jsx,tsx,mdx}',
    './src/@layouts/**/*.{js,ts,jsx,tsx,mdx}',
    './src/@menu/**/*.{js,ts,jsx,tsx,mdx}',
    './src/views/**/*.{js,ts,jsx,tsx,mdx}'
  ],
  theme: {
    extend: {
      fontFamily: {
        editorial: ['Georgia', 'Cambria', '"Times New Roman"', 'Times', 'serif']
      }
    }
  },
  corePlugins: {
    preflight: false
  },
  plugins: []
}

export default config
