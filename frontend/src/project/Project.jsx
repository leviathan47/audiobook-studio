import { useEffect, useState } from 'react'
import { api } from '../api'
import { length, plural } from '../format'
import { Backdrop } from '../ui/Backdrop'
import { Book } from '../ui/Book'
import { CaretLeft, Tick } from '../ui/icons'
import { JobStatus } from '../ui/JobStatus'
import { open, opened } from '../ui/opened'
import { useJobs, usePlayer } from '../ui/player'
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
  const notify = useToast()
  const [starting, setStarting] = useState(false)
  const { project, missing, active, jobs } = book
  const { renew } = usePlayer()
  useEffect(() => {
    if (project) renew(project)
  }, [project, renew])

  if (missing) {
    return (
      <div className="wrap page-plain">
        <h1>This book isn't here</h1>
        <p>It may have been deleted. Look in Deleted books, under <a className="link" href="#/">My books</a>.</p>
      </div>
    )
  }
  if (!project) {
    const known = opened.id === id ? opened.book : null
    return (
      <div className="project" aria-busy="true">
        {known && <Backdrop book={known} soft />}
        {known && <div className="wrap with-book"><aside className="stand"><Book book={known} eager /></aside></div>}
      </div>
    )
  }
  if (opened.id !== id) open(project)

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
    if (at === 0) next = <a className="button button-main" href={`#/book/${id}/voice`}>Next: choose a voice</a>
    else if (at < 3 && waiting.length && !narrating)
      next = (
        <button className="button button-main" disabled={starting} onClick={make}>
          {heard ? `Read ${plural(waiting.length, 'more chapter')}` : 'Make the audiobook'}
        </button>
      )
    else if (at === 1) next = <a className="button button-main" href={`#/book/${id}/listen`}>Next: listen</a>
    else if (at === 2 && !waiting.length) next = <a className="button button-main" href={`#/book/${id}/finish`}>Save or share</a>
  }

  const reading = !project.chapters.length && project.scanned > 0
  const facts = reading ? plural(project.scanned, 'scanned page')
    : `${plural(included.length, 'chapter')}, ${waiting.length ? `about ${length(project.estimate)}` : length(project.duration)}`
  return (
    <div className={`project project-${STEPS[at][0]}`}>
      <Backdrop book={project} soft />
      <header className="bar">
        <a className="icon-button" href="#/" aria-label="Back to my books"><CaretLeft size={21} weight="bold" /></a>
        <h1>{project.title}</h1>
        <nav aria-label="Steps">
          <ol>
            {STEPS.map(([key, label], i) => (
              <li key={key}>
                <a href={`#/book/${id}/${key}`} aria-current={i === at ? 'step' : undefined}>
                  {(i < at || (heard && i < 2)) && i !== at ? <Tick size={15} weight="bold" /> : <b>{i + 1}</b>}
                  {label}
                </a>
              </li>
            ))}
          </ol>
        </nav>
        <div className="bar-end">
          <span className="saving" role="status">{book.saving}</span>
          {next}
        </div>
      </header>
      {shownJob && <div className="wrap"><JobStatus job={shownJob} /></div>}
      {at === 1 || at === 3 ? (
        <div className="wrap with-book">
          <aside className="stand">
            <Book book={project} eager />
            <div className="stand-label">
              <strong>{project.title}</strong>
              {project.author && <span>{project.author}</span>}
              <span>{facts}</span>
            </div>
          </aside>
          <div className="with-book-main">
            <Tab book={book} project={project} start={start} busy={starting || active.some((job) => job.type !== 'animate')} narrating={narrating} />
          </div>
        </div>
      ) : (
        <Tab book={book} project={project} start={start} busy={starting || active.length > 0} narrating={narrating} />
      )}
    </div>
  )
}
