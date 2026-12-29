import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Maximize2, Pause, Play, RotateCcw, RotateCw, SkipBack, SkipForward, Volume2, VolumeX, X } from 'lucide-react'
import { clock } from '../format'
import { PlayerContext, savePosition } from './player'
import { dressPlayer } from './look'
import { Stage } from './Stage'
import { Waveform } from './Waveform'
import { useToast } from './toast'

const SPEEDS = [0.8, 1, 1.25, 1.5, 1.75, 2]

export function PlayerProvider({ children }) {
  const audio = useRef(null)
  const seekTo = useRef(0)
  const lastSave = useRef(0)
  const [track, setTrack] = useState(null) // { project: {id, title}, chapters, index }
  const [playing, setPlaying] = useState(false)
  const [time, setTime] = useState(0)
  const [speed, setSpeed] = useState(1)
  const [muted, setMuted] = useState(false)
  const [onStage, setOnStage] = useState(false)
  const sound = useRef(null) // { context, analyser }, made the first time the listening room opens
  const notify = useToast()

  const chapter = track?.chapters[track.index] ?? null

  const load = useCallback((project, chapters, index, at) => {
    const element = audio.current
    const next = chapters[index]
    seekTo.current = at
    element.src = next.audio.url
    element.playbackRate = element.defaultPlaybackRate
    element.play().catch(() => {})
    setTrack({ project, chapters, index })
    setTime(at)
  }, [])

  const play = useCallback(
    (project, chapterId, at) => {
      const chapters = project.chapters.filter((c) => c.included && c.audio)
      const index = Math.max(0, chapters.findIndex((c) => c.id === chapterId))
      if (!chapters.length) return
      const current = track?.chapters[track.index]
      if (current?.audio.url === chapters[index].audio.url) {
        if (at !== undefined) audio.current.currentTime = at
        audio.current.play().catch(() => {})
        return
      }
      load({ id: project.id, title: project.title, cover: project.cover, look: project.look }, chapters, index, at ?? 0)
    },
    [load, track],
  )

  const toggle = useCallback(() => {
    const element = audio.current
    if (!element?.src) return
    if (element.paused) element.play().catch(() => {})
    else element.pause()
  }, [])

  const seek = useCallback((seconds) => {
    const element = audio.current
    if (!element?.duration) return
    element.currentTime = Math.max(0, Math.min(element.duration, seconds))
    setTime(element.currentTime)
  }, [])

  const step = (change) => {
    const index = track.index + change
    if (index >= 0 && index < track.chapters.length) load(track.project, track.chapters, index, 0)
  }

  const listen = useCallback(() => sound.current?.analyser, [])
  const openStage = useCallback(() => {
    if (!sound.current) {
      const context = new AudioContext()
      const analyser = context.createAnalyser()
      context.createMediaElementSource(audio.current).connect(analyser)
      analyser.connect(context.destination)
      sound.current = { context, analyser }
    }
    sound.current.context.resume()
    setOnStage(true)
  }, [])

  const close = () => {
    audio.current.pause()
    audio.current.removeAttribute('src')
    setTrack(null)
  }

  useEffect(() => {
    const onKey = (event) => {
      const tag = event.target.tagName
      if (event.code !== 'Space' || /INPUT|TEXTAREA|SELECT|BUTTON|A|SUMMARY/.test(tag) || !audio.current?.src) return
      event.preventDefault()
      toggle()
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [toggle])

  function onTimeUpdate(event) {
    const now = event.target.currentTime
    setTime(now)
    if (Math.abs(now - lastSave.current) > 3) {
      lastSave.current = now
      savePosition(track.project.id, { chapter: chapter.id, time: now })
    }
  }

  const value = useMemo(
    () => ({ projectId: track?.project.id, chapter, playing, time, play, toggle, seek, openStage }),
    [track, chapter, playing, time, play, toggle, seek, openStage],
  )

  return (
    <PlayerContext.Provider value={value}>
      {children}
      <audio
        ref={audio}
        muted={muted}
        onPlay={() => {
          sound.current?.context.resume()
          setPlaying(true)
        }}
        onPause={() => setPlaying(false)}
        onTimeUpdate={onTimeUpdate}
        onLoadedMetadata={(e) => {
          if (seekTo.current) e.target.currentTime = Math.min(seekTo.current, e.target.duration)
          seekTo.current = 0
        }}
        onEnded={() => (track.index + 1 < track.chapters.length ? step(1) : setPlaying(false))}
        onError={(e) => {
          if (e.target.getAttribute('src')) notify("This chapter's audio couldn't be played. Narrate it again.", { error: true })
        }}
      />
      {chapter && onStage && (
        <Stage project={track.project} chapter={chapter} playing={playing} time={time} toggle={toggle} seek={seek} listen={listen} onClose={() => setOnStage(false)} />
      )}
      {chapter && (
        <section className="player" aria-label="Player" style={dressPlayer(track.project.look)}>
          <div className="player-buttons">
            <button className="icon-button" aria-label="Previous chapter" disabled={!track.index} onClick={() => step(-1)}>
              <SkipBack size={18} />
            </button>
            <button className="icon-button" aria-label="Back 10 seconds" onClick={() => seek(time - 10)}>
              <RotateCcw size={18} />
            </button>
            <button className="play-button" aria-label={playing ? 'Pause' : 'Play'} onClick={toggle}>
              {playing ? <Pause size={20} fill="currentColor" /> : <Play size={20} fill="currentColor" />}
            </button>
            <button className="icon-button" aria-label="Forward 10 seconds" onClick={() => seek(time + 10)}>
              <RotateCw size={18} />
            </button>
            <button
              className="icon-button"
              aria-label="Next chapter"
              disabled={track.index + 1 >= track.chapters.length}
              onClick={() => step(1)}
            >
              <SkipForward size={18} />
            </button>
          </div>
          <a className="player-title" href={`#/book/${track.project.id}/listen`}>
            <img src={track.project.cover} alt="" width="44" height="44" />
            <strong>{chapter.title}</strong>
            <span>{track.project.title}</span>
          </a>
          <div className="player-scrub">
            <Waveform peaks={chapter.audio.peaks} played={time / chapter.audio.duration} points={200} />
            <input
              type="range"
              aria-label="Position in chapter"
              aria-valuetext={clock(time)}
              min={0}
              max={chapter.audio.duration}
              step={0.1}
              value={Math.min(time, chapter.audio.duration)}
              onChange={(e) => seek(Number(e.target.value))}
            />
          </div>
          <span className="player-time">
            {clock(time)} / {clock(chapter.audio.duration)}
          </span>
          <select
            aria-label="Playback speed"
            value={speed}
            onChange={(e) => {
              const next = Number(e.target.value)
              audio.current.playbackRate = next
              audio.current.defaultPlaybackRate = next
              setSpeed(next)
            }}
          >
            {SPEEDS.map((s) => (
              <option key={s} value={s}>
                {s}×
              </option>
            ))}
          </select>
          <button className="icon-button" aria-label={muted ? 'Turn sound on' : 'Mute'} onClick={() => setMuted(!muted)}>
            {muted ? <VolumeX size={18} /> : <Volume2 size={18} />}
          </button>
          <button className="icon-button" aria-label="Open the listening room" title="Listening room" onClick={openStage}>
            <Maximize2 size={18} />
          </button>
          <button className="icon-button" aria-label="Close player" onClick={close}>
            <X size={18} />
          </button>
        </section>
      )}
    </PlayerContext.Provider>
  )
}
