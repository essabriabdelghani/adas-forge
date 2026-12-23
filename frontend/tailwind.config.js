/**
 * ADAS-Forge design tokens — "engineering cockpit".
 * Two surfaces with a meaning: light paper = what you read and edit; dark cockpit = what is live or simulated.
 * Role colours (one per kind of actor) are used everywhere an agent appears:
 *   ai (violet) = generative step · code (blue) = deterministic checks · memory (cyan) · signal (amber) = you, the human.
 * Status colours stay reserved for outcomes: pass (green), fail (red), signal (amber = needs a human).
 */
export default {
  content: ['./index.html', './src/**/*.{ts,tsx}'],
  theme: {
    extend: {
      colors: {
        paper: '#E9EEF4', sheet: '#F8FAFC', ink: '#0F1B2E', inksoft: '#22385C', graphite: '#55637A', rule: '#CBD5E1', mist: '#EEF2F7',
        signal: '#F2A516', signalsoft: '#FFF3D6', pass: '#16855F', passsoft: '#E3F6EE', fail: '#C83A2B', failsoft: '#FDECEA', trace: '#2456D6',
        cockpit: { DEFAULT: '#0A1121', 2: '#0F1930', 3: '#16223D', line: '#22304F', text: '#C9D5EA', dim: '#7F8FAD' },
        ai: { DEFAULT: '#9B5DE5', soft: '#F1E8FC', glow: '#C4A2F5' },
        code: { DEFAULT: '#3B7BF0', soft: '#E3ECFD', glow: '#8DB4FA' },
        mem: { DEFAULT: '#0EA5BF', soft: '#DDF5F9', glow: '#67D8EA' },
        radar: '#3BE0F0',
      },
      fontFamily: {
        display: ['"Bricolage Grotesque"', 'system-ui', 'sans-serif'],
        sans: ['"Instrument Sans"', 'system-ui', 'sans-serif'],
        mono: ['"JetBrains Mono"', 'ui-monospace', 'Menlo', 'monospace'],
      },
      boxShadow: {
        card: '0 1px 0 rgba(15,27,46,.04), 0 12px 30px -18px rgba(15,27,46,.30)',
        lift: '0 18px 44px -18px rgba(15,27,46,.50)',
        glow: '0 0 0 1px rgba(59,224,240,.18), 0 20px 50px -20px rgba(59,224,240,.35)',
      },
      keyframes: {
        flow: { to: { strokeDashoffset: '-24' } },
        rise: { from: { opacity: '0', transform: 'translateY(6px)' }, to: { opacity: '1', transform: 'none' } },
        sweep: { from: { transform: 'rotate(0deg)' }, to: { transform: 'rotate(360deg)' } },
        ping2: { '0%': { transform: 'scale(1)', opacity: '.7' }, '100%': { transform: 'scale(1.9)', opacity: '0' } },
      },
      animation: {
        flow: 'flow .9s linear infinite',
        rise: 'rise .35s ease-out both',
        sweep: 'sweep 3.2s linear infinite',
        ping2: 'ping2 1.6s ease-out infinite',
      },
    },
  },
  plugins: [],
}
