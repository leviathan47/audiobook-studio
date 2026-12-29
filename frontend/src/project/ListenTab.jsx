import { Fragment, useEffect, useRef, useState } from 'react'
import { CircleAlert, CircleCheck, Maximize2, Pause, Play } from 'lucide-react'
import { clock } from '../format'
import { Waveform } from '../ui/Waveform'
import { readPosition, usePlayer } from '../ui/player'
import { useMarks } from '../ui/useMarks'

/** Sentences grouped the way they were spoken: a longer pause starts a new paragraph. */
function paragraphs(marks) {
  const groups = []
  marks.forEach(([start, , text], index) => {
    if (!index || start - marks[index - 1][1] > 0.4) groups.push([])
    groups.at(-1).push({ index, start, text })
  })
  return groups
}

function ReadAlong({ project, chapter }) {
  const player = usePlayer()
  const marks = useMarks(project.id, chapter)
  const active = useRef(null)
  const isCurrent = player.chapter?.id === chapter.id
  const at = isCurrent ? marks.findLastIndex((m) => m[0] <= player.time + 0.05) : -1

  useEffect(() => {
    if (player.playing) active.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [at, player.playing])

  if (!marks.length) return <p>This chapter was made without sentence times, so there is no text to follow.</p>
  return (
    <div className="read-along">
      {paragraphs(marks).map((lines) => (
        <p key={lines[0].index}>
          {lines.map(({ index, start, text }) => (
            <Fragment key={index}>
              <span
                ref={index === at ? active : null}
                role="button"
                tabIndex={0}
                className={index === at ? 'now' : ''}
                onClick={() => player.play(project, chapter.id, start)}
                onKeyDown={(e) => e.key === 'Enter' && player.play(project, chapter.id, start)}
              >
                {text}
              </span>{' '}
            </Fragment>
          ))}
        </p>
      ))}
    </div>
  )
}

export default function ListenTab({ project, start, busy, narrating }) {
  const player = usePlayer()
  const chapters = project.chapters.filter((c) => c.included)
  const playable = chapters.filter((c) => c.audio)
  const [picked, setPicked] = useState(null)
  const saved = readPosition(project.id)
  const inPlayer = player.projectId === project.id ? player.chapter?.id : null
  const shown = playable.find((c) => c.id === (picked ?? inPlayer ?? saved?.chapter)) ?? playable[0]

  if (!playable.length) {
    return (
      <div className="wrap page">
        <header className="step-head">
          <h2>{narrating ? 'Your first chapter is on its way' : 'Nothing to hear yet'}</h2>
          <p>
            {narrating
              ? 'You can listen to each chapter as soon as it is ready. You can also close this page, and Sonora carries on.'
              : 'Press "Make the audiobook" above and Sonora starts reading.'}
          </p>
        </header>
      </div>
    )
  }
  const resume = saved && !inPlayer && playable.find((c) => c.id === saved.chapter)
  return (
    <div className="wrap">
    <div className="listen">
      <aside className="chapters">
        {resume && saved.time > 5 && (
          <button className="button button-main button-big" onClick={() => player.play(project, resume.id, saved.time)}>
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
                  {chapter.audio && (
                    <Waveform peaks={chapter.audio.peaks} points={90} played={inPlayer === chapter.id ? player.time / chapter.audio.duration : 0} />
                  )}
                </button>
                {problems > 0 && <CircleAlert size={16} className="bad" aria-label="Needs a listen" />}
                <span className="hint">{chapter.audio ? clock(chapter.audio.duration) : ''}</span>
              </li>
            )
          })}
        </ol>
      </aside>
      <div className="sheet">
        <h2>{shown.title}</h2>
        <button
          className="button button-spark"
          onClick={() => {
            const from = saved?.chapter === shown.id ? saved.time : 0
            player.play(project, shown.id, inPlayer === shown.id ? undefined : from)
            player.openStage()
          }}
        >
          <Maximize2 size={17} /> Open the listening room
        </button>
        {shown.state === 'outdated' && (
          <p className="note">
            The text or settings changed after this was read aloud.{' '}
            <button className="link" disabled={busy} onClick={() => start('narrate', { chapters: [shown.id] })}>
              Read it again
            </button>
          </p>
        )}
        {shown.audio.checks.every((c) => c.ok) ? (
          <p className="checks"><CircleCheck size={18} className="good" /> The sound is good: steady volume, no noise and no long gaps.</p>
        ) : (
          <ul className="checks">
            {shown.audio.checks.filter((c) => !c.ok).map((check) => (
              <li key={check.name}><CircleAlert size={18} className="bad" /> {check.name}: {check.detail}</li>
            ))}
          </ul>
        )}
        <ReadAlong key={shown.id} project={project} chapter={shown} />
      </div>
    </div>
    </div>
  )
}
