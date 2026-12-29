import { useEffect, useRef, useState } from 'react'
import { clock, plural } from '../format'
import { Book } from '../ui/Book'
import { Back, Forward, Good, List, Moon, Next, Pause, Play, Previous, Warning } from '../ui/icons'
import { readPosition, usePlayer } from '../ui/player'
import { useMarks } from '../ui/useMarks'
import { firstName } from '../ui/voices'
import { Waveform } from '../ui/Waveform'

const SPEEDS = [0.8, 1, 1.25, 1.5, 1.75, 2]

/** The sentence being read, with its words lighting up in step with the voice. */
function Spoken({ mark, time }) {
  const [start, end, text] = mark
  const reached = ((time + 0.25 - start) / Math.max(0.3, end - start)) * text.length
  // Each word with the place where it begins.
  const words = [...text.matchAll(/\S+\s*/g)]
  return words.map((word) => (
    <i key={word.index} className={word.index <= reached ? 'said' : ''}>{word[0]}</i>
  ))
}

function Words({ marks, at, time, onPick }) {
  const box = useRef(null)
  const active = useRef(null)
  const placed = useRef(false)
  useEffect(() => {
    const line = active.current
    if (!line) return
    box.current.scrollTo({ top: line.offsetTop - box.current.clientHeight * 0.36, behavior: placed.current ? 'smooth' : 'instant' })
    placed.current = true
  }, [at, marks])
  if (!marks.length) return <p className="words-missing">This chapter was made without sentence times, so there is no text to follow.</p>
  return (
    <div className="words" ref={box} tabIndex={0} role="group" aria-label="Text of the chapter">
      {marks.map((mark, index) => (
        <button
          key={index}
          ref={index === at ? active : null}
          className={index === at ? 'now' : ''}
          aria-current={index === at ? 'true' : undefined}
          onClick={() => onPick(mark[0])}
        >
          {index === at ? <Spoken mark={mark} time={time} /> : mark[2]}
        </button>
      ))}
    </div>
  )
}

function ChapterList({ chapters, shown, onPick }) {
  return (
    <ol className="chapter-list" aria-label="Chapters">
      {chapters.map((chapter) => {
        const problem = chapter.audio?.checks.find((c) => !c.ok)
        return (
          <li key={chapter.id}>
            <button disabled={!chapter.audio} aria-current={chapter.id === shown.id ? 'true' : undefined} onClick={() => onPick(chapter)}>
              <strong>{chapter.title}</strong>
              {problem && <Warning size={18} className="bad" aria-label={`${problem.name}: ${problem.detail}`} />}
              <span>{chapter.audio ? clock(chapter.audio.duration) : 'Not ready yet'}</span>
            </button>
          </li>
        )
      })}
    </ol>
  )
}

function Listening({ project, chapters, shown, start, busy }) {
  const player = usePlayer()
  const [choosing, setChoosing] = useState(false)
  const current = player.projectId === project.id && player.chapter?.id === shown.id
  const saved = readPosition(project.id)
  const time = current ? player.time : saved?.chapter === shown.id ? saved.time : 0
  const marks = useMarks(project.id, shown)
  const at = Math.max(0, marks.findLastIndex((m) => m[0] <= time + 0.05))
  const { duration, peaks, checks } = shown.audio
  const problems = checks.filter((c) => !c.ok)
  const playing = current && player.playing
  const from = (seconds) => player.play(project, shown.id, Math.max(0, Math.min(duration - 0.1, seconds)))
  const playable = chapters.filter((c) => c.audio)
  const index = playable.findIndex((c) => c.id === shown.id)
  const go = (change) => player.play(project, playable[index + change].id, 0)

  return (
    <div className="listening">
      <aside className="listening-book">
        <Book book={project} eager />
        <div className="listening-caption">
          <div>
            <strong>{shown.title}</strong>
            <span>Read by {firstName(shown.settings.voice ?? project.narrator)}</span>
          </div>
          <button className="icon-button" aria-label="Chapters" aria-expanded={choosing} onClick={() => setChoosing(!choosing)}><List size={26} /></button>
        </div>
      </aside>
      {choosing ? (
        <ChapterList
          chapters={chapters}
          shown={shown}
          onPick={(chapter) => {
            player.play(project, chapter.id, 0)
            setChoosing(false)
          }}
        />
      ) : (
        <Words key={shown.id} marks={marks} at={at} time={time} onPick={from} />
      )}
      <div className="controls">
        <div className="scrub">
          <Waveform peaks={peaks} played={time / duration} points={150} />
          <input
            type="range" aria-label="Position in chapter" aria-valuetext={clock(time)} min={0} max={duration} step={0.1}
            value={Math.min(time, duration)} onChange={(e) => (current ? player.seek(Number(e.target.value)) : from(Number(e.target.value)))}
          />
        </div>
        <div className="times"><span>{clock(time)}</span><span>{clock(duration)}</span></div>
        <div className="control-row">
          <label className="pill-select">
            <span>{player.speed}×</span>
            <select aria-label="Playback speed" value={player.speed} onChange={(e) => player.changeSpeed(Number(e.target.value))}>
              {SPEEDS.map((s) => <option key={s} value={s}>{s}×</option>)}
            </select>
          </label>
          <button className="icon-button" aria-label="Previous chapter" disabled={index < 1} onClick={() => go(-1)}><Previous size={27} weight="fill" /></button>
          <button className="icon-button" aria-label="Back 10 seconds" onClick={() => from(time - 10)}><Back size={29} /></button>
          <button className="play-button" aria-label={playing ? 'Pause' : 'Play'} onClick={() => (current ? player.toggle() : from(time))}>
            {playing ? <Pause size={30} weight="fill" /> : <Play size={30} weight="fill" />}
          </button>
          <button className="icon-button" aria-label="Forward 10 seconds" onClick={() => from(time + 10)}><Forward size={29} /></button>
          <button className="icon-button" aria-label="Next chapter" disabled={index + 1 >= playable.length} onClick={() => go(1)}><Next size={27} weight="fill" /></button>
          <label className={`pill-select ${player.sleepAt ? 'pill-on' : ''}`} title="Stop by itself">
            <Moon size={26} weight={player.sleepAt ? 'fill' : 'regular'} />
            <select
              aria-label="Sleep timer"
              value={player.sleepAt === 'chapter' ? 'chapter' : player.sleepAt ? 'set' : ''}
              onChange={(e) => player.setSleepAt(e.target.value === 'chapter' ? 'chapter' : Number(e.target.value) ? Date.now() + Number(e.target.value) * 60000 : null)}
            >
              <option value="">Keep playing</option>
              {typeof player.sleepAt === 'number' && <option value="set">Stops at {new Date(player.sleepAt).toLocaleTimeString([], { hour: 'numeric', minute: '2-digit' })}</option>}
              <option value="chapter">Stop after this chapter</option>
              {[15, 30, 60].map((m) => <option key={m} value={m}>Stop in {m} minutes</option>)}
            </select>
          </label>
        </div>
        {shown.state === 'outdated' ? (
          <p className="sound-note">
            <Warning size={18} className="bad" /> The text or voice changed after this was read.{' '}
            <button className="link" disabled={busy} onClick={() => start('narrate', { chapters: [shown.id] })}>Read it again</button>
          </p>
        ) : problems.length ? (
          <p className="sound-note"><Warning size={18} className="bad" /> {problems.map((c) => `${c.name}: ${c.detail}`).join(' ')}</p>
        ) : (
          <p className="sound-note"><Good size={18} /> Sound checked: steady volume, no noise, no long gaps</p>
        )}
      </div>
    </div>
  )
}

export default function ListenTab({ project, start, busy, narrating }) {
  const player = usePlayer()
  const chapters = project.chapters.filter((c) => c.included)
  const playable = chapters.filter((c) => c.audio)
  const inPlayer = player.projectId === project.id ? player.chapter?.id : null
  const shown = playable.find((c) => c.id === (inPlayer ?? readPosition(project.id)?.chapter)) ?? playable[0]

  if (!playable.length) {
    return (
      <div className="listening listening-empty">
        <aside className="listening-book">
          <Book book={project} eager />
          <div className="listening-caption"><div><strong>{project.title}</strong><span>{plural(chapters.length, 'chapter')}</span></div></div>
        </aside>
        <div>
          <h2>{narrating ? 'Your first chapter is on its way' : 'Nothing to hear yet'}</h2>
          <p>
            {narrating
              ? 'You can listen to each chapter as soon as it is ready. You can also close this page, and Sonora carries on.'
              : 'Press "Make the audiobook" above and Sonora starts reading.'}
          </p>
        </div>
      </div>
    )
  }
  return <Listening project={project} chapters={chapters} shown={shown} start={start} busy={busy} />
}
