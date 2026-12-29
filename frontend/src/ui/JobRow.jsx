import { api } from '../api'
import { when } from '../format'
import { Meter } from './controls'
import { isActive, useJobs } from './player'
import { useToast } from './toast'

const NAMES = { narrate: 'Reading aloud', export: 'Audio files', publish: 'YouTube kit', read: 'Scanned pages', animate: 'Animation' }
const STATES = { queued: 'Waiting', running: 'Working', done: 'Done', failed: 'Stopped', cancelled: 'Cancelled' }

export function JobRow({ job, showBook = true }) {
  const { refresh } = useJobs()
  const notify = useToast()
  const act = (action) => async () => {
    try {
      await api.post(`/jobs/${job.id}/${action}`)
    } catch (error) {
      notify(error.message, { error: true })
    }
    refresh()
  }
  return (
    <li className={`job job-${job.status}`}>
      <div className="job-main">
        <div className="job-head">
          <strong>{NAMES[job.type]}</strong>
          {showBook && <a href={`#/book/${job.project_id}`}>{job.project_title}</a>}
          <span className="job-state">
            {STATES[job.status]}
            {job.status === 'running' && ` ${Math.round(job.progress * 100)}%`}
          </span>
        </div>
        {isActive(job) && <Meter value={job.progress} label={NAMES[job.type]} />}
        <p className={job.status === 'failed' ? 'job-error' : 'hint'}>
          {job.status === 'failed' ? job.error : job.message || 'Waiting for its turn'}
          {job.finished_at && <time dateTime={job.finished_at}>{when(job.finished_at)}</time>}
        </p>
      </div>
      {isActive(job) && (
        <button className="button" onClick={act('cancel')}>
          Cancel
        </button>
      )}
      {(job.status === 'failed' || job.status === 'cancelled') && (
        <button className="button" onClick={act('retry')}>
          Retry
        </button>
      )}
    </li>
  )
}
