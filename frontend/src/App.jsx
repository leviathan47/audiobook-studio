import { useEffect, useState } from 'react'
import { AudioLines, Heart, Library as LibraryIcon, ListOrdered, Mic, Settings as SettingsIcon } from 'lucide-react'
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

const LINKS = [
  ['', 'Library', LibraryIcon],
  ['queue', 'Queue', ListOrdered],
  ['voices', 'Voices', Mic],
  ['settings', 'Settings', SettingsIcon],
]

// Set VITE_DONATE_URL in frontend/.env.local to show the link. Donating never unlocks anything.
const DONATE_URL = import.meta.env.VITE_DONATE_URL

function Shell() {
  const [page, id, tab] = useRoute()
  const { jobs, online } = useJobs()
  const active = jobs.filter(isActive).length

  return (
    <div className="shell">
      <a className="skip" href="#main" onClick={(e) => { e.preventDefault(); document.getElementById('main').focus() }}>
        Skip to content
      </a>
      <nav className="rail" aria-label="Main">
        <a className="brand" href="#/">
          <AudioLines size={24} />
          <span>Sonora</span>
        </a>
        {LINKS.map(([path, label, Icon]) => {
          const current = page === path || (path === '' && page === 'book')
          return (
            <a key={label} href={`#/${path}`} aria-current={current ? 'page' : undefined}>
              <Icon size={19} />
              <span>{label}</span>
              {path === 'queue' && active > 0 && (
                <b className="tally" aria-label={`${active} running`}>
                  {active}
                </b>
              )}
            </a>
          )
        })}
        {DONATE_URL?.startsWith('https://') && (
          <a className="donate" href={DONATE_URL} target="_blank" rel="noreferrer">
            <Heart size={19} />
            <span>Support Sonora</span>
          </a>
        )}
      </nav>
      <main id="main" tabIndex={-1}>
        {!online && (
          <p className="offline" role="alert">
            Sonora isn't answering. Check that its window is still open. This page reconnects by itself.
          </p>
        )}
        {page === 'book' && id ? (
          <Project key={id} id={id} tab={tab || 'manuscript'} />
        ) : page === 'queue' ? (
          <Queue />
        ) : page === 'voices' ? (
          <Voices />
        ) : page === 'settings' ? (
          <Settings />
        ) : (
          <Library />
        )}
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
