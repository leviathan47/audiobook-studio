import { useCallback, useEffect, useState } from 'react'
import { api } from '../api'
import { DOING, length, plural } from '../format'
import { Backdrop } from '../ui/Backdrop'
import { Book } from '../ui/Book'
import { Dialog, FileButton, Meter } from '../ui/controls'
import { Download, Play, Plus, Search, Trash, Undo } from '../ui/icons'
import { ACCEPT, useImport } from '../ui/importing'
import { open } from '../ui/opened'
import { isActive, readPosition, useJobs } from '../ui/player'
import { useToast } from '../ui/toast'
import { firstName } from '../ui/voices'

/** Where a book stands, and the one thing to do next. */
function standing(book) {
  if (book.scanned > 0 && !book.chapters) return { text: 'A scanned book. Sonora has to read its pages first.', next: 'Read the pages', to: 'text' }
  if (!book.ready) return { text: `${plural(book.chapters, 'chapter')}, about ${length(book.estimate)} when read aloud.`, next: 'Choose a voice', to: 'voice' }
  if (book.ready < book.chapters) return { text: `${book.ready} of ${plural(book.chapters, 'chapter')} read aloud so far.`, next: 'Carry on', to: 'listen' }
  return { text: `${plural(book.chapters, 'chapter')}, ${length(book.duration)}.`, next: 'Listen', to: 'listen' }
}

const STEP = { narrate: 'listen', read: 'text' }

/** A little variety, always the same for the same book, so the shelf doesn't look printed. */
const height = (book) => 0.9 + (parseInt(book.id.slice(0, 2), 16) % 11) / 100

function Shelved({ book, job, onDelete }) {
  const label = job ? `${DOING[job.type]}, ${Math.round(job.progress * 100)}%`
    : !book.ready ? (book.chapters ? 'Not read yet' : 'Scanned pages')
    : book.ready < book.chapters ? `${book.ready} of ${book.chapters} chapters` : length(book.duration)
  return (
    <li style={{ '--tall': height(book) }}>
      <a href={`#/book/${book.id}/${standing(book).to}`} aria-label={`${book.title}. ${label}`} onClick={() => open(book)}>
        <Book book={book} />
      </a>
      <div className="shelf-label">
        {job && <Meter value={job.progress} label={`Progress of ${book.title}`} />}
        <span>{label}</span>
        <button className="icon-button" aria-label={`Delete ${book.title}`} onClick={() => onDelete(book)}><Trash size={17} /></button>
      </div>
    </li>
  )
}

function Featured({ book, job }) {
  const { text, next, to } = standing(book)
  const started = to === 'listen' && readPosition(book.id)
  const finished = book.ready > 0 && book.ready === book.chapters
  return (
    <section className="hero">
      <Backdrop book={book} />
      <div className="wrap hero-inside">
        <div>
          <h1 className={book.title.length > 28 ? 'long' : ''}>{book.title}</h1>
          <p>
            {[book.author, finished && `Read by ${firstName(book.narrator)}`].filter(Boolean).join('. ')}
            <br />
            {job ? `${DOING[job.type]}, ${Math.round(job.progress * 100)}% done.` : text}
          </p>
          <div className="button-row">
            <a className="button button-main button-big" href={`#/book/${book.id}/${job ? STEP[job.type] ?? 'finish' : to}`} onClick={() => open(book)}>
              {to === 'listen' && !job && <Play size={20} weight="fill" />}
              {job ? 'See how it is going' : started ? 'Continue listening' : next}
            </a>
            {finished && !job && (
              <a className="button button-glass button-big" href={`#/book/${book.id}/finish`} onClick={() => open(book)}><Download size={20} weight="bold" /> Save or share</a>
            )}
          </div>
        </div>
        {!book.look.painting && <Book book={book} eager still />}
      </div>
    </section>
  )
}

const FIRST = { art: '/api/paintings/moon', look: { painting: 'moon', focus: [0.3, 0.55] } }

function Welcome() {
  const { importing, importBook } = useImport()
  return (
    <section className="hero welcome">
      <Backdrop book={FIRST} />
      <div className="wrap hero-inside">
        <div>
          <h1>Turn any book into an audiobook</h1>
          <p>Add a PDF, EPUB or Word file. Sonora finds the chapters, you pick a voice, and it reads the whole book aloud.</p>
        </div>
      </div>
      <div className="shelves">
        <ul className="wrap">
          <li className="slot">
            <FileButton accept={ACCEPT} className="empty-place" onFile={importBook} disabled={Boolean(importing)}>
              <Plus size={34} />
              <strong>{importing ? 'Opening your book' : 'Choose a book'}</strong>
              <span>{importing || 'Or drop the file anywhere on this page'}</span>
            </FileButton>
          </li>
        </ul>
      </div>
    </section>
  )
}

function DeletedBooks({ onClose, onChange }) {
  const [books, setBooks] = useState(null)
  const [sure, setSure] = useState(null)
  const notify = useToast()
  const load = useCallback(() => api.get('/projects?deleted=true').then(setBooks), [])
  useEffect(() => {
    load().catch((error) => notify(error.message, { error: true }))
  }, [load, notify])
  const act = async (work) => {
    try {
      await work()
      await load()
      onChange()
    } catch (error) {
      notify(error.message, { error: true })
    }
    setSure(null)
  }
  return (
    <Dialog title="Deleted books" onClose={onClose}>
      {books?.length === 0 && <p>There are no deleted books.</p>}
      <ul className="plain-list">
        {books?.map((book) => (
          <li key={book.id}>
            <span>{book.title}</span>
            <button className="button" onClick={() => act(() => api.post(`/projects/${book.id}/restore`))}>
              <Undo size={16} /> Restore
            </button>
            {sure === book.id ? (
              <button className="button button-danger" onClick={() => act(() => api.delete(`/projects/${book.id}?forever=true`))}>
                Yes, delete its audio too
              </button>
            ) : (
              <button className="button" onClick={() => setSure(book.id)}>
                Delete forever
              </button>
            )}
          </li>
        ))}
      </ul>
    </Dialog>
  )
}

export default function Library() {
  const [books, setBooks] = useState(null)
  const [query, setQuery] = useState('')
  const [showDeleted, setShowDeleted] = useState(false)
  const { jobs, online } = useJobs()
  const notify = useToast()
  const finished = jobs.filter((job) => !isActive(job)).length

  const load = useCallback(() => api.get('/projects').then(setBooks), [])
  useEffect(() => {
    // Runs again when a job finishes or the connection returns.
    load().catch((error) => error.status && notify(error.message, { error: true }))
  }, [load, notify, finished, online])

  async function remove(book) {
    try {
      await api.delete(`/projects/${book.id}`)
      await load()
      notify(`Deleted "${book.title}".`, {
        action: 'Undo',
        onAction: () => api.post(`/projects/${book.id}/restore`).then(load),
      })
    } catch (error) {
      notify(error.message, { error: true })
    }
  }

  const jobOf = (book) => jobs.find((j) => j.project_id === book.id && isActive(j))
  const shown = (books ?? []).filter((b) => `${b.title} ${b.author}`.toLowerCase().includes(query.trim().toLowerCase()))
  if (!books) return <div className="hero" aria-busy="true" />

  return (
    <div className="library">
      {books.length ? <Featured book={books[0]} job={jobOf(books[0])} /> : <Welcome />}
      {books.length > 0 && (
        <>
          <header className="wrap shelf-head">
            <h2>Your books</h2>
            {books.length > 5 && (
              <label className="search">
                <Search size={17} />
                <input type="search" placeholder="Search" aria-label="Search your books" value={query} onChange={(e) => setQuery(e.target.value)} />
              </label>
            )}
          </header>
          <div className="shelves">
            <ul className="wrap">
              {shown.map((book) => <Shelved key={book.id} book={book} onDelete={remove} job={jobOf(book)} />)}
              {!shown.length && <li className="nothing">No book matches "{query}".</li>}
            </ul>
          </div>
        </>
      )}
      <div className="wrap library-foot">
        <button className="link quiet" onClick={() => setShowDeleted(true)}>Deleted books</button>
        <a className="link quiet" href="https://www.metmuseum.org/art/collection" target="_blank" rel="noreferrer">Paintings from The Met's open collection</a>
      </div>
      {showDeleted && <DeletedBooks onClose={() => setShowDeleted(false)} onChange={load} />}
    </div>
  )
}
