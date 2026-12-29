import { JobRow } from '../ui/JobRow'
import { isActive, useJobs } from '../ui/player'

export default function Queue() {
  const { jobs } = useJobs()
  const active = jobs.filter(isActive).reverse()
  const past = jobs.filter((job) => !isActive(job))
  return (
    <div className="page page-narrow">
      <header className="page-head">
        <h1>Queue</h1>
      </header>
      {active.length ? (
        <ul className="jobs">
          {active.map((job) => (
            <JobRow key={job.id} job={job} />
          ))}
        </ul>
      ) : (
        <p>Nothing is running. Open a book and press Narrate to start.</p>
      )}
      <p className="hint">You can close this page while Sonora works. If the computer restarts, jobs continue where they stopped.</p>
      {past.length > 0 && (
        <>
          <h2>Finished</h2>
          <ul className="jobs">
            {past.map((job) => (
              <JobRow key={job.id} job={job} />
            ))}
          </ul>
        </>
      )}
    </div>
  )
}
