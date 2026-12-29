import { useCallback, useEffect, useState } from 'react'
import { BookUp, Search, Trash2, Undo2 } from 'lucide-react'
import { api } from '../api'
import { length, plural } from '../format'
import { Dialog, FileButton, Meter } from '../ui/controls'
import { isActive, useJobs } from '../ui/player'
import { useToast } from '../ui/toast'

const ACCEPT = '.pdf,.epub,.docx,.txt,.html,.htm'

function BookCard({ book, job, onDelete }) {
  const left = book.chapters - book.ready
  return (
    <li className="book">
      <a href={`#/book/${book.id}`}>
        <img src={book.cover} alt="" width="240" height="240" loading="lazy" />
        <strong>{book.title}</strong>
        {book.author && <span>{book.author}</span>}
      </a>
      {job ? (
        <>
          <Meter value={job.progress} label={`Progress of ${book.title}`} />
          <p className="hint">{job.message || 'Waiting for its turn'}</p>
        </>
      ) : (
        <p className="hint">
          {book.scanned > 0 && !book.chapters
            ? 'Scanned book, waiting to be read'
            : left === 0 && book.chapters > 0
            ? `${length(book.duration)}, ready to export`
            : `${plural(left, 'chapter')} to narrate, about ${length(book.estimate)} in all`}
        </p>
      )}
      <button className="icon-button book-delete" aria-label={`Delete ${book.title}`} onClick={() => onDelete(book)}>
        <Trash2 size={17} />
      </button>
    </li>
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

  const shown = (books ?? []).filter((b) => `${b.title} ${b.author}`.toLowerCase().includes(query.trim().toLowerCase()))
  const empty = books?.length === 0

  return (
    <div
      className="page"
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
      <header className="page-head">
        <h1>Library</h1>
        {books?.length > 3 && (
          <label className="search">
            <Search size={16} />
            <input type="search" placeholder="Search your books" aria-label="Search your books" value={query} onChange={(e) => setQuery(e.target.value)} />
          </label>
        )}
        <button className="button" onClick={() => setShowDeleted(true)}>
          Deleted books
        </button>
      </header>

      <div className={`drop ${empty ? 'drop-large' : ''} ${dragging ? 'drop-over' : ''}`}>
        <BookUp size={empty ? 40 : 26} strokeWidth={1.5} />
        <div>
          <strong>{importing ? `Reading ${importing}` : empty ? 'Drop your first book here' : 'Drop a book here'}</strong>
          <p>
            {importing
              ? 'Finding chapters and cleaning up the text.'
              : 'PDF, EPUB, Word, text or HTML. Sonora finds the chapters and prepares the text for narration.'}
          </p>
        </div>
        <FileButton className="button button-main" accept={ACCEPT} onFile={importBook} disabled={Boolean(importing)}>
          Choose a file
        </FileButton>
      </div>

      <ul className="books">
        {shown.map((book) => (
          <BookCard key={book.id} book={book} onDelete={remove} job={jobs.find((j) => j.project_id === book.id && isActive(j))} />
        ))}
      </ul>
      {query && !shown.length && <p>No book matches "{query}".</p>}
      {showDeleted && <DeletedBooks onClose={() => setShowDeleted(false)} onChange={load} />}
    </div>
  )
}
