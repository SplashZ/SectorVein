/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,ts,jsx,tsx}'],
  theme: {
    extend: {
      fontFamily: {
        sans: [
          'Inter',
          '-apple-system',
          'BlinkMacSystemFont',
          '"PingFang SC"',
          '"Hiragino Sans GB"',
          '"Microsoft YaHei"',
          'sans-serif',
        ],
      },
      colors: {
        canvas: '#F7F8FA',
        ink: {
          primary: '#0F172A',
          secondary: '#475569',
          muted: '#94A3B8',
        },
        brand: {
          direct: '#2563EB',
          indirect: '#0284C7',
          equity: '#D97706',
          ecosystem: '#0D9488',
        },
        ashare: {
          up: '#DC2626',
          upBg: '#FEF2F2',
          down: '#059669',
          downBg: '#ECFDF5',
        },
      },
      boxShadow: {
        card: '0 2px 8px rgba(15, 23, 42, 0.04)',
        cardHover: '0 6px 18px rgba(15, 23, 42, 0.08)',
        cardSelected: '0 0 0 2px #2563EB, 0 8px 24px rgba(37, 99, 235, 0.16)',
        anchor: '0 12px 32px rgba(15, 23, 42, 0.18)',
        drawer: '-8px 0 30px rgba(15, 23, 42, 0.06)',
      },
    },
  },
  plugins: [],
};
