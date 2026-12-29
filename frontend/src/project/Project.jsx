import { useState } from 'react'
import { api } from '../api'
import { length, plural } from '../format'
import { JobRow } from '../ui/JobRow'
import { useJobs } from '../ui/player'
import { useToast } from '../ui/toast'
import { useProject } from './useProject'
import { Strip } from './Strip'
import Manuscript from './Manuscript'
import VoicesTab from './VoicesTab'
import SoundTab from './SoundTab'
import ListenTab from './ListenTab'
import ExportTab from './ExportTab'
import PublishTab from './PublishTab'

const TABS = [
  ['manuscript', 'Manuscript', Manuscript],
  ['voices', 'Voices', VoicesTab],
  ['sound', 'Sound', SoundTab],
  ['listen', 'Listen', ListenTab],
  ['export', 'Export', ExportTab],
  ['publish', 'Publish', PublishTab],
]

export default function Project({ id, tab }) {
  const book = useProject(id)
  const { refresh } = useJobs()
  const notify = useToast()
  const [starting, setStarting] = useState(false)
  const { project, missing, active, jobs } = book

  if (missing) {
    return (
      <div className="page">
        <h1>This book isn't here</h1>
        <p>
          It may have been deleted. Look in Deleted books in your <a href="#/">library</a>.
        </p>
      </div>
    )
  }
  if (!project) return <div className="page" aria-busy="true" />

  async function start(type, body) {
    setStarting(true)
    try {
      await book.flush()
      await api.post(`/projects/${id}/${type}`, body)
    } catch (error) {
      notify(error.message, { error: true })
    }
    await refresh()
    setStarting(false)
  }

  const narrating = active.find((job) => job.type === 'narrate')
  const waiting = project.chapters.filter((c) => c.included && c.state !== 'ready')
  const failed = !active.length && jobs[0]?.status === 'failed' ? jobs[0] : null
  const Tab = (TABS.find(([key]) => key === tab) ?? TABS[0])[2]

  return (
    <div className="project">
      <header className="booth">
        <div className="booth-head">
          <img src={project.cover} alt="" width="72" height="72" />
          <div>
            <h1>{project.title}</h1>
            <p>
              {[project.author, project.chapters.length === 0 && project.scanned > 0 ? plural(project.scanned, 'scanned page') : plural(project.chapters.filter((c) => c.included).length, 'chapter'),
                project.chapters.length === 0 ? null : waiting.length ? `about ${length(project.estimate)}` : length(project.duration)].filter(Boolean).join(', ')}
            </p>
          </div>
          <span className="saving" role="status">{book.saving}</span>
          {!narrating && waiting.length > 0 && (
            <button className="button button-signal" disabled={starting} onClick={() => start('narrate', {})}>
              Narrate {plural(waiting.length, 'chapter')}
            </button>
          )}
          {!narrating && !waiting.length && project.chapters.length > 0 && tab !== 'export' && (
            <a className="button button-signal" href={`#/book/${id}/export`}>
              Export
            </a>
          )}
        </div>
        <Strip project={project} narrating={narrating?.message} />
        {(active.length > 0 || failed) && (
          <ul className="jobs jobs-booth">
            {(failed ? [failed] : active).map((job) => (
              <JobRow key={job.id} job={job} showBook={false} />
            ))}
          </ul>
        )}
        <nav className="tabs" aria-label="Book">
          {TABS.map(([key, label]) => (
            <a key={key} href={`#/book/${id}/${key}`} aria-current={key === tab ? 'page' : undefined}>
              {label}
            </a>
          ))}
        </nav>
      </header>
      <Tab book={book} project={project} start={start} busy={starting || active.length > 0} />
    </div>
  )
}
