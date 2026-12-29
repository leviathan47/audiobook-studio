import { useEffect, useState } from 'react'
import { api } from '../api'
import { DOING, timeLeft } from '../format'
import { Meter } from './controls'
import { useJobs } from './player'
import { useToast } from './toast'

const STOPPED = { narrate: 'The narration stopped', export: 'The audio files were not finished', publish: 'The video was not finished', read: 'Reading the pages stopped', animate: 'The animation was not finished' }

function useNow(every) {
  const [now, setNow] = useState(() => Date.now())
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), every)
    return () => clearInterval(timer)
  }, [every])
  return now
}

/** What Sonora is doing to a book right now, or why it stopped. */
export function JobStatus({ job }) {
  const { refresh } = useJobs()
  const notify = useToast()
  const now = useNow(5000)
  const act = (action) => async () => {
    try {
      await api.post(`/jobs/${job.id}/${action}`)
    } catch (error) {
      notify(error.message, { error: true })
    }
    refresh()
  }
  if (job.status === 'failed') {
    return (
      <div className="doing doing-failed" role="alert">
        <strong>{STOPPED[job.type]}</strong>
        <p>{job.error}</p>
        <button className="button button-main" onClick={act('retry')}>Try again</button>
      </div>
    )
  }
  const left = job.status === 'running' && job.type !== 'animate' ? timeLeft(job, now) : ''
  return (
    <div className="doing">
      <div className="doing-head">
        <b className="doing-percent">{Math.round(job.progress * 100)}%</b>
        <span>
          <strong>{job.status === 'queued' ? 'Waiting for another job to finish' : DOING[job.type]}</strong>
          <small>{[job.message, left].filter(Boolean).join('. ')}</small>
        </span>
        <button className="button button-glass" onClick={act('cancel')}>Stop</button>
      </div>
      <Meter value={job.progress} label={DOING[job.type]} />
    </div>
  )
}
