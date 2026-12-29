export function clock(seconds) {
  if (!Number.isFinite(seconds)) return '0:00'
  const total = Math.floor(seconds)
  const h = Math.floor(total / 3600)
  const m = Math.floor(total / 60) % 60
  const s = String(total % 60).padStart(2, '0')
  return h ? `${h}:${String(m).padStart(2, '0')}:${s}` : `${m}:${s}`
}

export function length(seconds) {
  const minutes = Math.round(seconds / 60)
  if (seconds < 60) return `${Math.max(1, Math.round(seconds))} sec`
  if (minutes < 60) return `${minutes} min`
  return `${Math.floor(minutes / 60)} hr ${minutes % 60} min`
}

export function bytes(n) {
  if (n < 1e6) return `${Math.max(1, Math.round(n / 1e3))} KB`
  return n < 1e9 ? `${(n / 1e6).toFixed(1)} MB` : `${(n / 1e9).toFixed(1)} GB`
}

export const plural = (n, word) => `${n.toLocaleString()} ${word}${n === 1 ? '' : 's'}`

export const when = (iso) =>
  new Date(iso).toLocaleString(undefined, { day: 'numeric', month: 'short', hour: 'numeric', minute: '2-digit' })

/** A guess from how long the job has taken so far. Empty until there is enough to go on. */
export function timeLeft(job, now) {
  const spent = (now - new Date(job.started_at)) / 1000
  if (!job.started_at || spent < 15 || job.progress < 0.04 || job.attempts > 1) return ''
  const left = (spent / job.progress) * (1 - job.progress)
  return left < 60 ? 'Less than a minute left' : `About ${length(left)} left`
}

export const DOING = { narrate: 'Reading your book aloud', export: 'Making your audio files', publish: 'Making your video', read: 'Reading the scanned pages', animate: 'Making your animation' }
