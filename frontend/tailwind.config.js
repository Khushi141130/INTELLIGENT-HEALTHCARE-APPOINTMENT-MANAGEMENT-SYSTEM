/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      fontFamily: { sans: ['Manrope', 'ui-sans-serif', 'system-ui', 'sans-serif'] },
      colors: {
        brand: {
          50: '#EEF5FF', 100: '#D9E8FF', 200: '#B7D3FF', 300: '#86B6FF', 400: '#4F93F7',
          500: '#2A78EE', 600: '#1D63D6', 700: '#184FAE', 800: '#17428A', 900: '#0B2545',
        },
        navy: { 700: '#12386B', 800: '#0E2C55', 900: '#0A2142', 950: '#06142A' },
      },
      boxShadow: {
        glass: '0 8px 32px rgba(29, 99, 214, 0.10)',
        'glass-dark': '0 8px 32px rgba(0, 0, 0, 0.35)',
      },
    },
  },
  plugins: [],
}
