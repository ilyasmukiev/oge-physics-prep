/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx,html}'],
  theme: {
    extend: {
      colors: {
        ink: {
          950: '#08080a',
          900: '#0e0e11',
          800: '#16161b',
          700: '#1d1d24',
          600: '#2a2a33',
          500: '#3a3a45',
          400: '#5a5a68',
          300: '#8e8e9c',
          200: '#bcbcc6',
          100: '#e6e6ec',
        },
        accent: {
          DEFAULT: '#5fb39a',
          soft: '#3d8a73',
          deep: '#2a5d4f',
        },
        signal: {
          easy: '#7fb285',
          medium: '#d4a056',
          hard: '#c97b71',
        },
      },
      fontFamily: {
        serif: ['"Source Serif 4"', 'Charter', 'Georgia', 'serif'],
        sans: ['"Inter Tight"', '-apple-system', 'BlinkMacSystemFont', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'SFMono-Regular', 'monospace'],
      },
      letterSpacing: {
        tightest: '-0.04em',
      },
      animation: {
        'fade-up': 'fadeUp 0.5s cubic-bezier(0.16, 1, 0.3, 1)',
        'fade-in': 'fadeIn 0.3s ease-out',
        'pulse-soft': 'pulseSoft 2.4s ease-in-out infinite',
      },
      keyframes: {
        fadeUp: { '0%': { opacity: '0', transform: 'translateY(8px)' }, '100%': { opacity: '1', transform: 'translateY(0)' } },
        fadeIn: { '0%': { opacity: '0' }, '100%': { opacity: '1' } },
        pulseSoft: { '0%,100%': { opacity: '0.7' }, '50%': { opacity: '1' } },
      },
    },
  },
  plugins: [],
};
