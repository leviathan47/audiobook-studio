import { useEffect, useState } from 'react'
import { Heart } from 'lucide-react'
import { JobsProvider } from './ui/JobsProvider'
import { PlayerProvider } from './ui/PlayerProvider'
import { ToastProvider } from './ui/ToastProvider'
import { isActive, useJobs } from './ui/player'
import Library from './pages/Library'
import Queue from './pages/Queue'
import Voices from './pages/Voices'
import Settings from './pages/Settings'
import Project from './project/Project'

function useRoute() {
  const [hash, setHash] = useState(window.location.hash)
  useEffect(() => {
    const update = () => setHash(window.location.hash)
    window.addEventListener('hashchange', update)
    return () => window.removeEventListener('hashchange', update)
  }, [])
  return hash.replace(/^#\/?/, '').split('/')
}

const LINKS = [['', 'My books'], ['voices', 'Voices'], ['settings', 'Settings']]

// Set VITE_DONATE_URL in frontend/.env.local to show the link. Donating never unlocks anything.
const DONATE_URL = import.meta.env.VITE_DONATE_URL

function Activity() {
  const active = useJobs().jobs.filter(isActive)
  if (!active.length) return <a href="#/queue">Activity</a>
  const job = active.find((j) => j.status === 'running') ?? active[0]
  return (
    <a href="#/queue" className="activity" aria-label={`Activity: ${active.length} running`}>
      <svg viewBox="0 0 24 24" width="20" height="20" aria-hidden="true">
        <circle cx="12" cy="12" r="9" />
        <circle cx="12" cy="12" r="9" pathLength="1" strokeDasharray={`${job.progress} 1`} />
      </svg>
      Working, {Math.round(job.progress * 100)}%
    </a>
  )
}

function Shell() {
  const [page, id, tab] = useRoute()
  const { online } = useJobs()
  const known = ['queue', 'voices', 'settings'].includes(page)
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [page, id])

  return (
    <div className="shell">
      <a className="skip" href="#main" onClick={(e) => { e.preventDefault(); document.getElementById('main').focus() }}>
        Skip to content
      </a>
      <header className={`top ${known ? 'top-plain' : ''}`}>
        <a className="brand" href="#/">
          <svg viewBox="0 0 32 32" width="30" height="30" aria-hidden="true">
            <circle cx="16" cy="16" r="13" /><circle cx="16" cy="16" r="8" /><circle className="brand-dot" cx="16" cy="16" r="3.2" />
          </svg>
          Sonora
        </a>
        <nav aria-label="Main">
          {LINKS.map(([path, label]) => (
            <a key={label} href={`#/${path}`} aria-current={page === path || (path === '' && !known) ? 'page' : undefined}>{label}</a>
          ))}
          <Activity />
          {DONATE_URL?.startsWith('https://') && (
            <a className="donate" href={DONATE_URL} target="_blank" rel="noreferrer"><Heart size={17} /> Support Sonora</a>
          )}
        </nav>
      </header>
      <main id="main" tabIndex={-1}>
        {!online && (
          <p className="offline" role="alert">
            Sonora isn't answering. Check that its window is still open. This page reconnects by itself.
          </p>
        )}
        {page === 'book' && id ? <Project key={id} id={id} tab={tab || 'text'} />
          : page === 'queue' ? <Queue />
          : page === 'voices' ? <Voices />
          : page === 'settings' ? <Settings />
          : <Library />}
      </main>
    </div>
  )
}

export default function App() {
  return (
    <ToastProvider>
      <JobsProvider>
        <PlayerProvider>
          <Shell />
        </PlayerProvider>
      </JobsProvider>
    </ToastProvider>
  )
}
