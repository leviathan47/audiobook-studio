import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { Back, Close, Expand, Forward, Next, Pause, Play, Previous } from './icons'
import { clock } from '../format'
import { PlayerContext, savePosition } from './player'
import { Waveform } from './Waveform'
import { useToast } from './toast'

export function PlayerProvider({ children }) {
  const audio = useRef(null)
  const seekTo = useRef(0)
  const lastSave = useRef(0)
  const [track, setTrack] = useState(null) // { project: {id, title}, chapters, index }
  const [playing, setPlaying] = useState(false)
  const [time, setTime] = useState(0)
  const [speed, setSpeed] = useState(1)
  const [sleepAt, setSleepAt] = useState(null) // a time in milliseconds, or 'chapter' for the end of this one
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
      load({ id: project.id, title: project.title, cover: project.cover }, chapters, index, at ?? 0)
    },
    [load, track],
  )

  // A new cover or title also shows in the small player.
  const renew = useCallback(({ id, title, cover }) => {
    setTrack((now) => (now?.project.id === id ? { ...now, project: { id, title, cover } } : now))
  }, [])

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

  const step = useCallback(
    (change) => {
      const index = track.index + change
      if (index >= 0 && index < track.chapters.length) load(track.project, track.chapters, index, 0)
    },
    [load, track],
  )

  const changeSpeed = useCallback((next) => {
    audio.current.playbackRate = next
    audio.current.defaultPlaybackRate = next
    setSpeed(next)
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
    if (typeof sleepAt === 'number' && Date.now() > sleepAt) {
      event.target.pause()
      setSleepAt(null)
    }
    if (Math.abs(now - lastSave.current) > 3) {
      lastSave.current = now
      savePosition(track.project.id, { chapter: chapter.id, time: now })
    }
  }

  const value = useMemo(
    () => ({
      projectId: track?.project.id, chapter, playing, time, speed, sleepAt, play, renew, toggle, seek, step, changeSpeed, setSleepAt,
      isFirst: !track?.index, isLast: !track || track.index + 1 >= track.chapters.length,
    }),
    [track, chapter, playing, time, speed, sleepAt, play, renew, toggle, seek, step, changeSpeed],
  )

  return (
    <PlayerContext.Provider value={value}>
      {children}
      <audio
        ref={audio}
        onPlay={() => setPlaying(true)}
        onPause={() => setPlaying(false)}
        onTimeUpdate={onTimeUpdate}
        onLoadedMetadata={(e) => {
          if (seekTo.current) e.target.currentTime = Math.min(seekTo.current, e.target.duration)
          seekTo.current = 0
        }}
        onEnded={() => {
          if (sleepAt === 'chapter') setSleepAt(null)
          if (sleepAt !== 'chapter' && track.index + 1 < track.chapters.length) step(1)
          else setPlaying(false)
        }}
        onError={(e) => {
          if (e.target.getAttribute('src')) notify("This chapter's audio couldn't be played. Narrate it again.", { error: true })
        }}
      />
      {chapter && (
        <section className="player" aria-label="Player">
          <div className="player-buttons">
            <button className="icon-button" aria-label="Previous chapter" disabled={!track.index} onClick={() => step(-1)}>
              <Previous size={19} weight="fill" />
            </button>
            <button className="icon-button" aria-label="Back 10 seconds" onClick={() => seek(time - 10)}>
              <Back size={20} />
            </button>
            <button className="play-button" aria-label={playing ? 'Pause' : 'Play'} onClick={toggle}>
              {playing ? <Pause size={20} weight="fill" /> : <Play size={20} weight="fill" />}
            </button>
            <button className="icon-button" aria-label="Forward 10 seconds" onClick={() => seek(time + 10)}>
              <Forward size={20} />
            </button>
            <button
              className="icon-button"
              aria-label="Next chapter"
              disabled={track.index + 1 >= track.chapters.length}
              onClick={() => step(1)}
            >
              <Next size={19} weight="fill" />
            </button>
          </div>
          <a className="player-title" href={`#/book/${track.project.id}/listen`}>
            <img src={track.project.cover} alt="" />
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
          <a className="icon-button" aria-label="Open the listening screen" href={`#/book/${track.project.id}/listen`}><Expand size={19} /></a>
          <button className="icon-button" aria-label="Close player" onClick={close}>
            <Close size={18} />
          </button>
        </section>
      )}
    </PlayerContext.Provider>
  )
}
