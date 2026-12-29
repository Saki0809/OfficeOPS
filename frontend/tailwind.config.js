/** @type {import('tailwindcss').Config} */
export default {
  content: ['./index.html', './src/**/*.{js,jsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        obsidian: {
          950: '#06080e',
          900: '#0a0f1c',
          850: '#0f1626',
          800: '#151d31',
          700: '#1e2842',
          600: '#2a3759',
        },
        accent: {
          blue: '#3b82f6',
          violet: '#7c3aed',
          cyan: '#06b6d4',
        },
      },
      fontFamily: {
        sans: ['Inter', 'system-ui', '-apple-system', 'Segoe UI', 'Roboto', 'sans-serif'],
      },
      animation: {
        'pulse-slow': 'pulse 3.2s cubic-bezier(0.4, 0, 0.6, 1) infinite',
        'orb-breathe': 'orbBreathe 4.2s ease-in-out infinite',
        'orb-speak': 'orbSpeak 1.6s ease-in-out infinite',
        'orb-spin': 'orbSpin 9s linear infinite',
        'orb-spin-fast': 'orbSpin 3.2s linear infinite',
        'ripple': 'ripple 2.1s cubic-bezier(0.16, 1, 0.3, 1) infinite',
        'ripple-delayed': 'ripple 2.1s cubic-bezier(0.16, 1, 0.3, 1) 0.7s infinite',
        'ripple-slow': 'ripple 3.6s cubic-bezier(0.16, 1, 0.3, 1) infinite',
        'float': 'floatSlow 5s ease-in-out infinite',
        'aurora': 'auroraShift 14s ease-in-out infinite alternate',
        'shimmer': 'shimmer 2.2s linear infinite',
      },
      keyframes: {
        orbBreathe: {
          '0%, 100%': { transform: 'scale(1)', filter: 'brightness(1) saturate(1.05)' },
          '50%': { transform: 'scale(1.045)', filter: 'brightness(1.18) saturate(1.2)' },
        },
        orbSpeak: {
          '0%, 100%': { transform: 'scale(1)' },
          '25%': { transform: 'scale(1.08)' },
          '50%': { transform: 'scale(0.98)' },
          '75%': { transform: 'scale(1.06)' },
        },
        orbSpin: {
          '0%': { transform: 'rotate(0deg)' },
          '100%': { transform: 'rotate(360deg)' },
        },
        ripple: {
          '0%': { transform: 'scale(0.88)', opacity: '0.65' },
          '100%': { transform: 'scale(1.65)', opacity: '0' },
        },
        floatSlow: {
          '0%, 100%': { transform: 'translateY(0px)' },
          '50%': { transform: 'translateY(-6px)' },
        },
        auroraShift: {
          '0%': { transform: 'translate3d(-4%, -2%, 0) scale(1)', opacity: '0.75' },
          '50%': { transform: 'translate3d(4%, 3%, 0) scale(1.08)', opacity: '1' },
          '100%': { transform: 'translate3d(-2%, 5%, 0) scale(1.03)', opacity: '0.8' },
        },
        shimmer: {
          '0%': { backgroundPosition: '-200% 0' },
          '100%': { backgroundPosition: '200% 0' },
        },
      },
    },
  },
  plugins: [],
};
