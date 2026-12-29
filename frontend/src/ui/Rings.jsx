import { useMemo } from 'react'

/** The rings of the book's cover. `done` runs from 0 to 1 and fills them from the inside out. */
export function Rings({ look, count = 12, done = 0, playing = false, className = '' }) {
  const paths = useMemo(
    () =>
      Array.from({ length: count }, (_, ring) => {
        const part = (ring + 1) / count
        const swell = Math.sin(part * Math.PI * 0.94) * 0.17
        const points = Array.from({ length: 121 }, (_, i) => {
          const angle = (i * 3 * Math.PI) / 180 - Math.PI / 2
          const wobble = look.waves.reduce((sum, [n, phase, strength]) => sum + Math.sin(angle * n + phase + ring * 0.21) * strength, 0) / 5
          const r = 196 * (0.1 + 0.88 * part) * (1 + swell * wobble)
          return `${(200 + r * Math.cos(angle)).toFixed(1)} ${(200 + r * Math.sin(angle)).toFixed(1)}`
        })
        return `M${points.join('L')}Z`
      }),
    [look, count],
  )
  return (
    <svg className={`rings ${playing ? 'rings-playing' : ''} ${className}`} viewBox="-20 -20 440 440" aria-hidden="true">
      {paths.map((d, ring) => {
        const filled = Math.max(0, Math.min(1, done * count - ring))
        return (
          <g key={ring} style={{ '--n': ring }}>
            <path d={d} />
            {filled > 0 && <path className="ring-done" d={d} pathLength="1" strokeDasharray={`${filled} 2`} />}
          </g>
        )
      })}
    </svg>
  )
}
