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
    screens: {
      sm: '600px',
      md: '900px',
      lg: '1200px',
      xl: '1536px'
    },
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
