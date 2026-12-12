/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'BlinkMacSystemFont', 'sans-serif'],
        manrope: ['Manrope', 'Inter', 'system-ui', 'sans-serif'],
      },
      colors: {
        noir: {
          bg: '#000000',
          surface: '#09090B',
          elevated: '#111115',
          crimson: '#EF233C',
          crimsonDeep: '#1A0505',
        },
      },
    },
  },
  plugins: [],
};
