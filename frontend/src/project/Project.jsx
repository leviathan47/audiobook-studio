import { useEffect, useRef, useState } from 'react'
import { Check } from 'lucide-react'
import { api } from '../api'
import { length, plural } from '../format'
import { JobStatus } from '../ui/JobStatus'
import { dress } from '../ui/look'
import { useJobs, usePlayer } from '../ui/player'
import { Room } from '../ui/Room'
import { useToast } from '../ui/toast'
import { useProject } from './useProject'
import Manuscript from './Manuscript'
import VoiceTab from './VoiceTab'
import ListenTab from './ListenTab'
import FinishTab from './FinishTab'

const STEPS = [
  ['text', 'Text', Manuscript],
  ['voice', 'Voice', VoiceTab],
  ['listen', 'Listen', ListenTab],
  ['finish', 'Finish', FinishTab],
]

export default function Project({ id, tab }) {
  const book = useProject(id)
  const { refresh } = useJobs()
  const player = usePlayer()
  const notify = useToast()
  const [starting, setStarting] = useState(false)
  const steps = useRef(null)
  // A new step starts at its top, even when the last one was scrolled down.
  useEffect(() => {
    const top = steps.current?.offsetTop
    if (top && window.scrollY > top) window.scrollTo(0, top)
  }, [tab])
  const { project, missing, active, jobs } = book

  if (missing) {
    return (
      <div className="wrap page page-plain">
        <h1>This book isn't here</h1>
        <p>It may have been deleted. Look in Deleted books, under <a className="link" href="#/">My books</a>.</p>
      </div>
    )
  }
  if (!project) return <div className="room room-book" aria-busy="true" />

  async function start(...kinds) {
    // start('narrate', {}) or several: start(['export', {…}], ['publish', {…}])
    const list = Array.isArray(kinds[0]) ? kinds : [kinds]
    setStarting(true)
    let ok = true
    try {
      await book.flush()
      for (const [type, body] of list) await api.post(`/projects/${id}/${type}`, body)
    } catch (error) {
      ok = false
      notify(error.message, { error: true })
    }
    await refresh()
    setStarting(false)
    return ok
  }

  const at = Math.max(0, STEPS.findIndex(([key]) => key === tab))
  const Tab = STEPS[at][2]
  const included = project.chapters.filter((c) => c.included)
  const waiting = included.filter((c) => c.state !== 'ready')
  const heard = included.some((c) => c.audio)
  const narrating = active.find((job) => job.type === 'narrate')
  const working = active.find((job) => job.status === 'running') ?? active[0]
  const shownJob = working ?? (jobs[0]?.status === 'failed' ? jobs[0] : null)
  const done = narrating ? narrating.progress * (waiting.length / included.length || 1) + (included.length - waiting.length) / (included.length || 1)
    : included.length ? (included.length - waiting.length) / included.length : 0
  const go = (step) => {
    window.location.hash = `#/book/${id}/${step}`
  }
  const make = async () => {
    if (await start('narrate', {})) {
      go('listen')
      window.scrollTo(0, 0)
    }
  }

  let next = null
  if (included.length) {
    if (at === 0) next = <a className="button button-spark" href={`#/book/${id}/voice`}>Next: choose a voice</a>
    else if (at < 3 && waiting.length && !narrating)
      next = (
        <button className="button button-spark" disabled={starting} onClick={make}>
          {heard ? `Read ${plural(waiting.length, 'more chapter')}` : 'Make the audiobook'}
        </button>
      )
    else if (at === 1) next = <a className="button button-spark" href={`#/book/${id}/listen`}>Next: listen</a>
    else if (at === 2 && !waiting.length) next = <a className="button button-spark" href={`#/book/${id}/finish`}>Next: save or share it</a>
  }

  const pages = !project.chapters.length && project.scanned > 0
  return (
    <div className="project" style={dress(project.look)}>
      <Room as="header" className="room-book" look={project.look} count={Math.min(16, Math.max(8, included.length))} done={Math.min(1, done)} playing={player.playing && player.projectId === id}>
        <div className="wrap room-head">
          <img src={project.cover} alt="" width="176" height="176" />
          <div>
            <h1>{project.title}</h1>
            {project.author && <p className="by">{project.author}</p>}
            {shownJob ? (
              <JobStatus job={shownJob} />
            ) : (
              <p>
                {pages ? plural(project.scanned, 'scanned page')
                  : `${plural(included.length, 'chapter')}, ${waiting.length ? `about ${length(project.estimate)} when it's read aloud` : `${length(project.duration)} long`}`}
              </p>
            )}
          </div>
        </div>
      </Room>
      <nav className="steps" aria-label="Steps" ref={steps}>
        <div className="wrap">
          <ol>
            {STEPS.map(([key, label], i) => {
              const past = i < at || (heard && i < 2)
              return (
                <li key={key}>
                  <a href={`#/book/${id}/${key}`} aria-current={i === at ? 'step' : undefined} className={past ? 'past' : ''}>
                    <b>{past && i !== at ? <Check size={16} strokeWidth={3} /> : i + 1}</b>
                    {label}
                  </a>
                </li>
              )
            })}
          </ol>
          {!working && <span className="saving" role="status">{book.saving}</span>}
          {working && <span className="steps-doing">Working, {Math.round(working.progress * 100)}%</span>}
          {next}
        </div>
      </nav>
      <Tab book={book} project={project} start={start} busy={starting || active.length > 0} narrating={narrating} />
    </div>
  )
}
