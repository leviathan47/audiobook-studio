import { useMemo } from 'react'

function outline(peaks, points) {
  const count = Math.min(points, peaks.length)
  const size = peaks.length / count
  const heights = Array.from({ length: count }, (_, i) => {
    const part = peaks.slice(Math.floor(i * size), Math.max(Math.floor(i * size) + 1, Math.floor((i + 1) * size)))
    return Math.max(2, Math.max(...part) * 0.46)
  })
  const step = 100 / count
  return heights.map((h, i) => `M${(i * step + step * 0.18).toFixed(3)} ${50 - h}h${(step * 0.64).toFixed(3)}v${h * 2}h${(-step * 0.64).toFixed(3)}z`).join('')
}

/** `played` runs from 0 to 1. */
export function Waveform({ peaks, played = 0, points = 160 }) {
  const path = useMemo(() => outline(peaks, points), [peaks, points])
  return (
    <svg className="waveform" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
      <path d={path} />
      {played > 0 && <path className="played" d={path} style={{ clipPath: `inset(0 ${100 - played * 100}% 0 0)` }} />}
    </svg>
  )
}
