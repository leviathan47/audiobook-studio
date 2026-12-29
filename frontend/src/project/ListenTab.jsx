import { useEffect, useRef, useState } from 'react'
import { CircleAlert, CircleCheck, Pause, Play } from 'lucide-react'
import { api } from '../api'
import { clock } from '../format'
import { readPosition, usePlayer } from '../ui/player'
import { useToast } from '../ui/toast'

function ReadAlong({ project, chapter }) {
  const player = usePlayer()
  const [marks, setMarks] = useState([])
  const notify = useToast()
  const active = useRef(null)
  const isCurrent = player.chapter?.id === chapter.id
  const at = isCurrent ? marks.findLastIndex((m) => m[0] <= player.time + 0.05) : -1

  useEffect(() => {
    let current = true
    api
      .get(`/projects/${project.id}/chapters/${chapter.id}/marks`)
      .then((data) => current && setMarks(data))
      .catch((error) => current && notify(error.message, { error: true }))
    return () => {
      current = false
    }
  }, [project.id, chapter.id, chapter.audio?.url, notify])

  useEffect(() => {
    if (player.playing) active.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [at, player.playing])

  if (!marks.length) return <p>This chapter was made without sentence times, so there is no text to follow.</p>
  return (
    <div className="read-along">
      {marks.map(([start, , text], index) => (
        <button key={index} ref={index === at ? active : null} className={index === at ? 'now' : ''} onClick={() => player.play(project, chapter.id, start)}>
          {text}
        </button>
      ))}
    </div>
  )
}

export default function ListenTab({ project, start, busy }) {
  const player = usePlayer()
  const chapters = project.chapters.filter((c) => c.included)
  const playable = chapters.filter((c) => c.audio)
  const [picked, setPicked] = useState(null)
  const saved = readPosition(project.id)
  const inPlayer = player.projectId === project.id ? player.chapter?.id : null
  const shown = playable.find((c) => c.id === (picked ?? inPlayer ?? saved?.chapter)) ?? playable[0]

  if (!playable.length) {
    return (
      <div className="page page-narrow">
        <h2>Nothing to listen to yet</h2>
        <p>Press Narrate above. You can listen to each chapter as soon as it is ready.</p>
      </div>
    )
  }
  const resume = saved && !inPlayer && playable.find((c) => c.id === saved.chapter)
  return (
    <div className="listen">
      <aside className="chapters">
        {resume && saved.time > 5 && (
          <button className="button button-main" onClick={() => player.play(project, resume.id, saved.time)}>
            Continue from {clock(saved.time)}
          </button>
        )}
        <ol aria-label="Chapters">
          {chapters.map((chapter) => {
            const isPlaying = inPlayer === chapter.id && player.playing
            const problems = chapter.audio?.checks.filter((c) => !c.ok).length
            return (
              <li key={chapter.id} className={chapter.id === shown.id ? 'selected' : ''}>
                <button
                  className="icon-button"
                  disabled={!chapter.audio}
                  aria-label={`${isPlaying ? 'Pause' : 'Play'} ${chapter.title}`}
                  onClick={() => (isPlaying ? player.toggle() : player.play(project, chapter.id))}
                >
                  {isPlaying ? <Pause size={16} fill="currentColor" /> : <Play size={16} fill="currentColor" />}
                </button>
                <button className="chapter-name" disabled={!chapter.audio} onClick={() => setPicked(chapter.id)}>
                  {chapter.title}
                </button>
                {problems > 0 && <CircleAlert size={16} className="bad" aria-label="Needs a listen" />}
                <span className="hint">{chapter.audio ? clock(chapter.audio.duration) : 'Not ready'}</span>
              </li>
            )
          })}
        </ol>
      </aside>
      <div className="sheet">
        <h2>{shown.title}</h2>
        {shown.state === 'outdated' && (
          <p className="note">
            The text or settings changed after this was narrated.{' '}
            <button className="link" disabled={busy} onClick={() => start('narrate', { chapters: [shown.id] })}>
              Narrate it again
            </button>
          </p>
        )}
        <ul className="checks">
          {shown.audio.checks.map((check) => (
            <li key={check.name} title={check.detail}>
              {check.ok ? <CircleCheck size={16} className="good" /> : <CircleAlert size={16} className="bad" />}
              {check.name}
              {!check.ok && <span className="hint">{check.detail}</span>}
            </li>
          ))}
        </ul>
        <ReadAlong key={shown.id} project={project} chapter={shown} />
      </div>
    </div>
  )
}
