/** @type {import('tailwindcss').Config} */
export default {
  content: [
    "./index.html",
    "./src/**/*.{js,jsx}",
  ],
  theme: {
    extend: {
      colors: {
        primary: {
          dark:    '#24342E',
          DEFAULT: '#406D5A',
          light:   '#84B39A',
        },
        secondary: '#84B39A',
        border:    '#C3D0C9',
        accent:    '#F7DA88',
        surface:   '#F8FAFA',
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', 'sans-serif'],
      },
      borderRadius: {
        lg: '0.75rem',
        xl: '1rem',
      },
      boxShadow: {
        card: '0 1px 3px 0 rgba(36,52,46,0.08), 0 1px 2px -1px rgba(36,52,46,0.06)',
        'card-md': '0 4px 6px -1px rgba(36,52,46,0.08), 0 2px 4px -2px rgba(36,52,46,0.06)',
      },
    },
  },
  plugins: [],
}
