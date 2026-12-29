import { useEffect, useRef } from 'react'
import { Pause, Play, RotateCcw, RotateCw, X } from 'lucide-react'
import { clock } from '../format'
import { dress } from './look'
import { useMarks } from './useMarks'

const RINGS = 22
const DELAY = 3 // frames before the voice reaches the next ring

/** Draws the cover's rings. Each sound starts in the middle and travels outwards. */
function useVoiceRings(canvas, look, listen, progress) {
  const live = useRef({ progress })
  useEffect(() => {
    live.current.progress = progress
  }, [progress])

  useEffect(() => {
    const element = canvas.current
    const context = element.getContext('2d')
    const still = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    const samples = new Uint8Array(1024)
    const past = new Array(RINGS * DELAY + 1).fill(0)
    let frame
    let smooth = 0

    function draw(now) {
      const box = element.getBoundingClientRect()
      const scale = Math.min(2, window.devicePixelRatio || 1)
      const width = Math.round(box.width * scale)
      const height = Math.round(box.height * scale)
      if (element.width !== width || element.height !== height) Object.assign(element, { width, height })
      context.clearRect(0, 0, width, height)

      const analyser = listen()
      if (analyser && !still) {
        analyser.getByteTimeDomainData(samples)
        const loud = Math.sqrt(samples.reduce((sum, v) => sum + (v - 128) ** 2, 0) / samples.length) / 128
        smooth += (Math.min(1, loud * 4.5) - smooth) * 0.35
      }
      past.unshift(smooth)
      past.pop()

      const reach = Math.min(width, height) * 0.49
      const turn = still ? 0 : now / 9000
      const filled = live.current.progress * RINGS
      context.lineJoin = 'round'
      context.lineCap = 'round'
      for (let ring = 0; ring < RINGS; ring++) {
        const part = (ring + 1) / RINGS
        const voice = past[ring * DELAY]
        const swell = Math.sin(part * Math.PI * 0.94) * (0.13 + voice * 0.34)
        const trace = (share) => {
          context.beginPath()
          const steps = Math.max(1, Math.round(160 * share))
          for (let i = 0; i <= steps; i++) {
            const angle = (i / 160) * 2 * Math.PI - Math.PI / 2
            const wobble = look.waves.reduce((sum, [n, phase, strength], k) => sum + Math.sin(angle * n + phase + ring * 0.21 + turn * (k % 2 ? 1 : -1)) * strength, 0) / 5
            const r = reach * (0.08 + 0.8 * part) * (1 + swell * wobble + voice * 0.05)
            context.lineTo(width / 2 + r * Math.cos(angle), height / 2 + r * Math.sin(angle))
          }
          context.stroke()
        }
        context.strokeStyle = look.ring
        context.lineWidth = scale * (1.6 + voice * 5)
        trace(1)
        const done = Math.max(0, Math.min(1, filled - ring))
        if (done > 0) {
          context.strokeStyle = look.spark
          context.lineWidth = scale * (2.4 + voice * 7)
          trace(done)
        }
      }
      frame = requestAnimationFrame(draw)
    }
    frame = requestAnimationFrame(draw)
    return () => cancelAnimationFrame(frame)
  }, [canvas, look, listen])
}

/** The listening room: the whole window in the book's colours, moving with the voice. */
export function Stage({ project, chapter, playing, time, toggle, seek, listen, onClose }) {
  const dialog = useRef(null)
  const canvas = useRef(null)
  const marks = useMarks(project.id, chapter)
  const at = Math.max(0, marks.findLastIndex((m) => m[0] <= time + 0.05))
  const duration = chapter.audio.duration
  useVoiceRings(canvas, project.look, listen, time / duration)
  useEffect(() => {
    dialog.current.showModal()
  }, [])

  const line = marks[at]?.[2] ?? chapter.title
  const size = line.length < 60 ? 'short' : line.length < 150 ? 'medium' : 'long'
  return (
    <dialog className="stage" ref={dialog} style={dress(project.look)} aria-label={`Listening to ${chapter.title}`} onClose={onClose}>
      <canvas ref={canvas} aria-hidden="true" />
      <header>
        <div>
          <strong>{project.title}</strong>
          <span>{chapter.title}</span>
        </div>
        <button className="icon-button" aria-label="Leave the listening room" onClick={() => dialog.current.close()}>
          <X size={26} />
        </button>
      </header>
      <div className="stage-words">
        <p className={`stage-now stage-${size}`} key={at}>{line}</p>
        {marks[at + 1] && (
          <button className="stage-next" onClick={() => seek(marks[at + 1][0])}>{marks[at + 1][2]}</button>
        )}
      </div>
      <footer>
        <button className="icon-button" aria-label="Back 10 seconds" onClick={() => seek(time - 10)}><RotateCcw size={24} /></button>
        <button className="play-button" autoFocus aria-label={playing ? 'Pause' : 'Play'} onClick={toggle}>
          {playing ? <Pause size={26} fill="currentColor" /> : <Play size={26} fill="currentColor" />}
        </button>
        <button className="icon-button" aria-label="Forward 10 seconds" onClick={() => seek(time + 10)}><RotateCw size={24} /></button>
        <input type="range" aria-label="Position in chapter" aria-valuetext={clock(time)} min={0} max={duration} step={0.1} value={Math.min(time, duration)} onChange={(e) => seek(Number(e.target.value))} />
        <span className="stage-time">{clock(time)} / {clock(duration)}</span>
      </footer>
    </dialog>
  )
}
