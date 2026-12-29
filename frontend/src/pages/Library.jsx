import { useCallback, useEffect, useState } from 'react'
import { Plus, Search, Trash2, Undo2 } from 'lucide-react'
import { api } from '../api'
import { DOING, length, plural } from '../format'
import { Dialog, FileButton, Meter } from '../ui/controls'
import { dress, HOUSE } from '../ui/look'
import { isActive, useJobs } from '../ui/player'
import { Room } from '../ui/Room'
import { useToast } from '../ui/toast'

const ACCEPT = '.pdf,.epub,.docx,.txt,.html,.htm'

/** Where a book stands, and the one thing to do next. */
function standing(book) {
  if (book.scanned > 0 && !book.chapters) return { text: 'A scanned book. Sonora has to read its pages first.', next: 'Read the pages', to: 'text' }
  if (!book.ready) return { text: `${plural(book.chapters, 'chapter')}, about ${length(book.estimate)} when it's read aloud.`, next: 'Choose a voice', to: 'voice' }
  if (book.ready < book.chapters) return { text: `${book.ready} of ${plural(book.chapters, 'chapter')} read aloud so far.`, next: 'Carry on', to: 'listen' }
  return { text: `Finished. ${length(book.duration)} long.`, next: 'Listen', to: 'listen' }
}

function BookCard({ book, job, onDelete }) {
  return (
    <li className="book" style={dress(book.look)}>
      <a href={`#/book/${book.id}/${standing(book).to}`}>
        <img src={book.cover} alt="" width="240" height="240" loading="lazy" />
        <strong>{book.title}</strong>
        <span>{book.author}</span>
      </a>
      {job ? <Meter value={job.progress} label={`Progress of ${book.title}`} /> : <p className="hint">{standing(book).text}</p>}
      <button className="icon-button book-delete" aria-label={`Delete ${book.title}`} onClick={() => onDelete(book)}>
        <Trash2 size={17} />
      </button>
    </li>
  )
}

function Latest({ book, job }) {
  const { text, next, to } = standing(book)
  return (
    <Room className="latest" look={book.look} count={14} done={job ? job.progress : book.chapters ? book.ready / book.chapters : 0}>
      <div className="wrap latest-inside">
        <a href={`#/book/${book.id}/${to}`} tabIndex={-1} aria-hidden="true"><img src={book.cover} alt="" width="300" height="300" /></a>
        <div>
          <h1>{book.title}</h1>
          {book.author && <p className="by">{book.author}</p>}
          <p>{job ? `${DOING[job.type]}, ${Math.round(job.progress * 100)}% done.` : text}</p>
          <a className="button button-spark button-big" href={`#/book/${book.id}/${job ? (job.type === 'narrate' ? 'listen' : job.type === 'read' ? 'text' : 'finish') : to}`}>
            {job ? 'See how it is going' : next}
          </a>
        </div>
      </div>
    </Room>
  )
}

function Welcome({ importing, importBook }) {
  return (
    <Room className="welcome" look={HOUSE} count={15} playing>
      <div className="wrap welcome-inside">
        <h1>Turn a book into an audiobook</h1>
        <p className="big">{importing ? `Opening ${importing} and finding its chapters.` : 'Drop a PDF, EPUB or Word file anywhere on this page.'}</p>
        <FileButton className="button button-spark button-big" accept={ACCEPT} onFile={importBook} disabled={Boolean(importing)}>
          {importing ? 'Opening your book' : 'Choose a book'}
        </FileButton>
        <ol className="how">
          <li><b>1</b> Add your book. Sonora finds the chapters.</li>
          <li><b>2</b> Pick a voice you like.</li>
          <li><b>3</b> Listen, then save it as an audiobook or a video.</li>
        </ol>
      </div>
    </Room>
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
              <Undo2 size={16} /> Restore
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
  const [importing, setImporting] = useState('')
  const [dragging, setDragging] = useState(false)
  const [showDeleted, setShowDeleted] = useState(false)
  const { jobs, online } = useJobs()
  const notify = useToast()
  const finished = jobs.filter((job) => !isActive(job)).length

  const load = useCallback(() => api.get('/projects').then(setBooks), [])
  useEffect(() => {
    // Runs again when a job finishes or the connection returns.
    load().catch((error) => error.status && notify(error.message, { error: true }))
  }, [load, notify, finished, online])

  async function importBook(file) {
    setImporting(file.name)
    try {
      const book = await api.upload('POST', '/projects', file)
      window.location.hash = `#/book/${book.id}`
    } catch (error) {
      notify(error.message, { error: true })
    }
    setImporting('')
  }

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
  if (!books) return <Room className="welcome" look={HOUSE} aria-busy="true" />

  return (
    <div
      className="library"
      style={dress(HOUSE)}
      onDragOver={(e) => {
        e.preventDefault()
        setDragging(true)
      }}
      onDragLeave={(e) => !e.currentTarget.contains(e.relatedTarget) && setDragging(false)}
      onDrop={(e) => {
        e.preventDefault()
        setDragging(false)
        if (e.dataTransfer.files[0] && !importing) importBook(e.dataTransfer.files[0])
      }}
    >
      {dragging && <div className="drop-over">Let go to add this book</div>}
      {books.length ? <Latest book={books[0]} job={jobOf(books[0])} /> : <Welcome importing={importing} importBook={importBook} />}
      <div className="wrap shelf">
        {books.length > 0 && (
          <>
            <header className="page-head">
              <h2>My books</h2>
              {books.length > 5 && (
                <label className="search">
                  <Search size={17} />
                  <input type="search" placeholder="Search your books" aria-label="Search your books" value={query} onChange={(e) => setQuery(e.target.value)} />
                </label>
              )}
            </header>
            <ul className="books">
              <li className="book-add">
                <FileButton className="add" accept={ACCEPT} onFile={importBook} disabled={Boolean(importing)}>
                  <Plus size={44} strokeWidth={1.5} />
                  <strong>{importing ? 'Opening your book' : 'Add a book'}</strong>
                  <span>{importing || 'PDF, EPUB, Word, text or HTML. You can also drop it here.'}</span>
                </FileButton>
              </li>
              {shown.map((book) => (
                <BookCard key={book.id} book={book} onDelete={remove} job={jobOf(book)} />
              ))}
            </ul>
            {query && !shown.length && <p>No book matches "{query}".</p>}
          </>
        )}
        <button className="link quiet" onClick={() => setShowDeleted(true)}>Deleted books</button>
      </div>
      {showDeleted && <DeletedBooks onClose={() => setShowDeleted(false)} onChange={load} />}
    </div>
  )
}
