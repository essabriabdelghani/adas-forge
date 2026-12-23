/** One stroke family (24px grid, 2px stroke) so every agent, page and action has a recognisable glyph. */
const PATHS = {
  check: ['M5 12.5l4.5 4.5L19 7.5'],
  alert: ['M12 8v5m0 3.5h.01', 'M10.3 4.2L2.6 18a2 2 0 001.7 3h15.4a2 2 0 001.7-3L13.7 4.2a2 2 0 00-3.4 0z'],
  arrow: ['M5 12h14m-5-5l5 5-5 5'],
  back: ['M19 12H5m5-5l-5 5 5 5'],
  plus: ['M12 5v14M5 12h14'],
  x: ['M6 6l12 12M18 6L6 18'],
  play: ['M7 5l12 7-12 7z'],
  pause: ['M8 5v14M16 5v14'],
  replay: ['M4 12a8 8 0 108-8 8.2 8.2 0 00-6 2.7', 'M4 4v4.5h4.5'],
  // agents
  scan: ['M4 8V5a1 1 0 011-1h3M16 4h3a1 1 0 011 1v3M20 16v3a1 1 0 01-1 1h-3M8 20H5a1 1 0 01-1-1v-3', 'M8 9h8M8 12h8M8 15h5'],
  scale: ['M12 4v16M8 20h8', 'M5 7h14', 'M5 7l-3 6a3 3 0 006 0z', 'M19 7l-3 6a3 3 0 006 0z'],
  brain: ['M12 3c4.4 0 8 1.3 8 3s-3.6 3-8 3-8-1.3-8-3 3.6-3 8-3z', 'M4 6v12c0 1.7 3.6 3 8 3s8-1.3 8-3V6', 'M4 12c0 1.7 3.6 3 8 3s8-1.3 8-3'],
  sparkles: ['M12 3l1.8 4.7L18.5 9.5l-4.7 1.8L12 16l-1.8-4.7L5.5 9.5l4.7-1.8z', 'M19 15l.8 2.2L22 18l-2.2.8L19 21l-.8-2.2L16 18l2.2-.8z'],
  gauge: ['M4.5 17a8.5 8.5 0 1115 0', 'M12 13l4-4', 'M12 13h.01'],
  target: ['M12 21a9 9 0 100-18 9 9 0 000 18z', 'M12 16a4 4 0 100-8 4 4 0 000 8z', 'M12 12h.01'],
  gate: ['M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6z', 'M9 12l2 2 4-4'],
  user: ['M12 12a4 4 0 100-8 4 4 0 000 8z', 'M4 21a8 8 0 0116 0'],
  cpu: ['M7 7h10v10H7z', 'M10 3v4M14 3v4M10 17v4M14 17v4M3 10h4M3 14h4M17 10h4M17 14h4'],
  // pages
  home: ['M4 11l8-7 8 7', 'M6 9.5V20h12V9.5'],
  diagram: ['M3 5h6v5H3zM15 14h6v5h-6zM15 5h6v5h-6z', 'M9 7.5h6M18 10v4'],
  flask: ['M9 3h6M10 3v6L4.5 18.5A1.7 1.7 0 006 21h12a1.7 1.7 0 001.5-2.5L14 9V3', 'M7 15h10'],
  film: ['M4 4h16v16H4z', 'M8 4v16M16 4v16M4 8h4M4 12h4M4 16h4M16 8h4M16 12h4M16 16h4'],
  link: ['M10 14a4 4 0 005.7 0l3-3a4 4 0 00-5.7-5.7l-1 1', 'M14 10a4 4 0 00-5.7 0l-3 3a4 4 0 005.7 5.7l1-1'],
  download: ['M12 4v11m-5-5l5 5 5-5', 'M4 20h16'],
  copy: ['M9 9h11v11H9z', 'M5 15H4V4h11v1'],
  info: ['M12 21a9 9 0 100-18 9 9 0 000 18z', 'M12 11v5M12 8h.01'],
  car: ['M5 17h14v-4l-2-5H7l-2 5z', 'M5 13h14', 'M7.5 17v2M16.5 17v2', 'M8 15h.01M16 15h.01'],
  radar: ['M12 12l6-6', 'M19.1 7.5A8 8 0 1012 20a8 8 0 007.6-5.5', 'M15.5 10A4 4 0 1012 16'],
  zap: ['M13 3L5 14h6l-1 7 8-11h-6z'],
  lock: ['M6 11h12v9H6z', 'M8.5 11V8a3.5 3.5 0 017 0v3'],
  layers: ['M12 4l9 5-9 5-9-5z', 'M3 14l9 5 9-5'],
  book: ['M5 4.5A1.5 1.5 0 016.5 3H19v15H6.5A1.5 1.5 0 005 19.5z', 'M5 19.5A1.5 1.5 0 006.5 21H19'],
  loop: ['M17 2l3 3-3 3', 'M20 5H9a5 5 0 00-5 5', 'M7 22l-3-3 3-3', 'M4 19h11a5 5 0 005-5'],
  clock: ['M12 21a9 9 0 100-18 9 9 0 000 18z', 'M12 7v5l3 2'],
  eye: ['M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7S2 12 2 12z', 'M12 15a3 3 0 100-6 3 3 0 000 6z'],
} as const

export type IconName = keyof typeof PATHS

export function Icon({ name, className = 'h-4 w-4', strokeWidth = 2 }: { name: IconName; className?: string; strokeWidth?: number }) {
  return (
    <svg viewBox="0 0 24 24" className={className} fill="none" stroke="currentColor" strokeWidth={strokeWidth} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {PATHS[name].map((d, i) => <path key={i} d={d} />)}
    </svg>
  )
}

/** Raw paths, to draw an icon inside another SVG (graphs, scenes). */
export function IconGlyph({ name, x, y, size = 20, color }: { name: IconName; x: number; y: number; size?: number; color: string }) {
  return (
    <svg x={x - size / 2} y={y - size / 2} width={size} height={size} viewBox="0 0 24 24" fill="none" stroke={color} strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      {PATHS[name].map((d, i) => <path key={i} d={d} />)}
    </svg>
  )
}
