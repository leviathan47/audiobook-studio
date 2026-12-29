import { useEffect, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import { FileButton } from './ui/controls'
import { Heart, Plus } from './ui/icons'
import { ImportProvider } from './ui/ImportProvider'
import { ACCEPT, useImport } from './ui/importing'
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
  const [shown, setHash] = useState(window.location.hash)
  const hash = useRef(shown)
  useEffect(() => {
    const update = () => {
      const next = window.location.hash
      const page = (value) => value.replace(/^#\/?/, '').split('/').slice(0, 3).join('/')
      if (!document.startViewTransition || page(next) === page(hash.current)) setHash(next)
      else {
        const change = document.startViewTransition(async () => {
          flushSync(() => setHash(next))
          // The book needs its final place before it can travel there. Never hold the page for long.
          for (let i = 0; i < 25 && document.querySelector('.project[aria-busy]'); i++) await new Promise((r) => setTimeout(r, 20))
        })
        change.ready.catch(() => {}) // skipped, for example because the window was resized
      }
      hash.current = next
    }
    window.addEventListener('hashchange', update)
    return () => window.removeEventListener('hashchange', update)
  }, [])
  return shown.replace(/^#\/?/, '').split('/')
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
  const { importing, importBook } = useImport()
  const known = ['queue', 'voices', 'settings'].includes(page)
  useEffect(() => {
    window.scrollTo(0, 0)
  }, [page, id, tab])

  return (
    <div className="shell">
      <a className="skip" href="#main" onClick={(e) => { e.preventDefault(); document.getElementById('main').focus() }}>
        Skip to content
      </a>
      {page !== 'book' && (
        <header className="top">
          <a className="brand" href="#/">Sonora</a>
          <nav aria-label="Main">
            {LINKS.map(([path, label]) => (
              <a key={label} href={`#/${path}`} aria-current={page === path || (path === '' && !known) ? 'page' : undefined}>{label}</a>
            ))}
            <Activity />
            {DONATE_URL?.startsWith('https://') && (
              <a className="donate" href={DONATE_URL} target="_blank" rel="noreferrer"><Heart size={17} /> Support Sonora</a>
            )}
          </nav>
          <FileButton className="button button-main" accept={ACCEPT} onFile={importBook} disabled={Boolean(importing)}>
            <Plus size={17} weight="bold" /> <span>{importing ? 'Opening your book' : 'Add a book'}</span>
          </FileButton>
        </header>
      )}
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
          <ImportProvider>
            <Shell />
          </ImportProvider>
        </PlayerProvider>
      </JobsProvider>
    </ToastProvider>
  )
}
