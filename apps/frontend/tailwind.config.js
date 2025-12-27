/** @type {import('tailwindcss').Config} */
export default {
  content: [
    './src/**/*.{js,jsx,ts,tsx}',
    './templates/**/*.{html,j2}',
  ],
  
  // Class-based dark mode (app is already dark-themed)
  darkMode: 'class',
  
  theme: {
    extend: {
      // === COLORS (from _variables.css) ===
      colors: {
        // Background colors (dark to light)
        bg: {
          primary: '#0a0e14',
          secondary: '#151922',
          tertiary: '#1f2430',
        },
        // Foreground colors (light to dark)
        fg: {
          primary: '#e6e1cf',
          secondary: '#b8b4a3',
          tertiary: '#707a8c',
        },
        // Accent colors
        accent: {
          green: '#8bd49c',
          blue: '#59c2ff',
          yellow: '#ffcb6b',
          red: '#f07178',
          purple: '#d4bfff',
          primary: '#8bd49c',
          'primary-dim': 'rgba(139, 212, 156, 0.2)',
          'primary-glow': 'rgba(139, 212, 156, 0.5)',
          cyan: '#95e6cb',
          'cyan-glow': 'rgba(149, 230, 203, 0.4)',
          'cyan-dim': 'rgba(149, 230, 203, 0.2)',
        },
        // Utility colors
        border: '#2d3640',
        // Dynamic palette (for event type colors)
        palette: {
          purple: '#8b5cf6',
          cyan: '#06b6d4',
          green: '#10b981',
          amber: '#f59e0b',
          orange: '#f97316',
          pink: '#ec4899',
          blue: '#3b82f6',
          yellow: '#eab308',
          red: '#ef4444',
          teal: '#14b8a6',
          violet: '#a855f7',
          rose: '#f43f5e',
          lime: '#84cc16',
          sky: '#0ea5e9',
          indigo: '#6366f1',
          emerald: '#22c55e',
          fuchsia: '#d946ef',
          slate: '#64748b',
        },
        // Glass effects
        glass: {
          bg: 'rgba(0, 0, 0, 0.75)',
          tag: 'rgba(0, 0, 0, 0.4)',
          border: 'rgba(82, 82, 82, 1)',
        },
      },
      
      // === TYPOGRAPHY ===
      fontFamily: {
        mono: ['Berkeley Mono', 'monospace'],
      },
      fontSize: {
        '2xs': '0.7em',
        'xs': '0.75em',
        'sm': '0.85em',
        'base': '0.9em',
        'md': '0.95em',
        'lg': '1em',
        'xl': '1.1em',
        '2xl': '1.2em',
        '3xl': '1.5em',
        '4xl': '1.8em',
      },
      
      // === SPACING (8px baseline grid) ===
      spacing: {
        '0': '0',
        '1': '0.25rem',   // 4px
        '2': '0.5rem',    // 8px
        '3': '0.75rem',   // 12px
        '4': '1rem',      // 16px
        '5': '1.5rem',    // 24px
        '6': '2rem',      // 32px
        '8': '3rem',      // 48px
        '10': '4rem',     // 64px
      },
      
      // === BORDER RADIUS ===
      borderRadius: {
        'none': '0',
        'sm': '2px',
        'md': '4px',
        'lg': '8px',
        'xl': '12px',
        'full': '50%',
      },
      
      // === TRANSITIONS ===
      transitionDuration: {
        'fast': '150ms',
        'base': '200ms',
        'slow': '300ms',
      },
      transitionTimingFunction: {
        'bounce': 'cubic-bezier(0.34, 1.56, 0.64, 1)',
        'standard': 'cubic-bezier(0.4, 0, 0.2, 1)',
      },
      
      // === ANIMATIONS ===
      animation: {
        'fade-in': 'fadeIn 0.3s ease-in-out',
        'fade-out': 'fadeOut 0.3s ease-in-out',
        'slide-up': 'slideUp 0.3s cubic-bezier(0.34, 1.56, 0.64, 1)',
        'pulse-glow': 'pulseGlow 2s ease-in-out infinite',
      },
      keyframes: {
        fadeIn: {
          '0%': { opacity: '0' },
          '100%': { opacity: '1' },
        },
        fadeOut: {
          '0%': { opacity: '1' },
          '100%': { opacity: '0' },
        },
        slideUp: {
          '0%': { opacity: '0', transform: 'translateY(10px)' },
          '100%': { opacity: '1', transform: 'translateY(0)' },
        },
        pulseGlow: {
          '0%, 100%': { boxShadow: '0 0 0 0 rgba(139, 212, 156, 0.4)' },
          '50%': { boxShadow: '0 0 20px 5px rgba(139, 212, 156, 0.2)' },
        },
      },
      
      // === Z-INDEX ===
      zIndex: {
        'base': '1',
        'poster-card': '10',
        'poster-expanded': '50',
        'header': '100',
        'filter-bar': '1000',
        'overlay-backdrop': '9000',
        'overlay-content': '9999',
        'modal': '10000',
      },
      
      // === COMPONENT-SPECIFIC ===
      aspectRatio: {
        'poster': '2 / 3',
      },
      width: {
        'poster-card': '300px',
        'grid-poster-min': '300px',
      },
      height: {
        'filter': '36px',
        'filter-bar': '76px',
        'btn-sm': '32px',
        'btn-md': '36px',
        'btn-lg': '40px',
      },
      
      // === BOX SHADOW ===
      boxShadow: {
        'glow-primary': '0 0 20px 5px rgba(139, 212, 156, 0.3)',
        'glow-cyan': '0 0 20px 5px rgba(149, 230, 203, 0.3)',
      },
    },
  },
  
  plugins: [
    require('@tailwindcss/forms'),
  ],
};
