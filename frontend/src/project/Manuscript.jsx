import { useCallback, useEffect, useRef, useState } from 'react'
import { ArrowDown, ArrowUp, GripVertical, Plus } from 'lucide-react'
import { api } from '../api'
import { length, plural } from '../format'
import { useToast } from '../ui/toast'

function Editor({ project, chapter, isLast, accept, reload, onSelect }) {
  const [draft, setDraft] = useState(null)
  const [state, setState] = useState('')
  const area = useRef(null)
  const timer = useRef(null)
  const unsaved = useRef(null)
  const chain = useRef(Promise.resolve())
  const saveRef = useRef(() => {}) // always the latest save, for timers
  const notify = useToast()
  const url = `/projects/${project.id}/chapters/${chapter.id}`

  useEffect(() => {
    let current = true
    api
      .get(url)
      .then((data) => current && setDraft({ title: data.title, text: data.text }))
      .catch((error) => current && notify(error.message, { error: true }))
    return () => {
      current = false
    }
  }, [url, notify])

  // Saves run one after another, so an older version can never land on top of a newer one.
  const save = useCallback(() => {
    clearTimeout(timer.current)
    chain.current = chain.current.then(async () => {
      const body = unsaved.current
      if (!body) return
      unsaved.current = null
      try {
        const keepalive = body.text === undefined || body.text.length < 15000
        await api.patch(url, body, { keepalive })
        if (!unsaved.current) setState('Saved')
        reload()
      } catch (error) {
        unsaved.current = { ...body, ...unsaved.current }
        setState('Not saved')
        notify(`${error.message} Your changes are still on this page.`, { error: true })
        if (!error.status) timer.current = setTimeout(() => saveRef.current(), 4000)
      }
    })
    return chain.current
  }, [url, reload, notify])

  useEffect(() => {
    saveRef.current = save
    const warn = (event) => {
      if (unsaved.current) {
        save()
        event.preventDefault()
      }
    }
    window.addEventListener('beforeunload', warn)
    return () => {
      window.removeEventListener('beforeunload', warn)
      save()
    }
  }, [save])

  function edit(fields) {
    setDraft((now) => ({ ...now, ...fields }))
    unsaved.current = { ...unsaved.current, ...fields }
    setState('Saving')
    clearTimeout(timer.current)
    timer.current = setTimeout(save, 800)
  }

  async function act(work) {
    await save()
    if (unsaved.current) return
    try {
      await work()
    } catch (error) {
      notify(error.message, { error: true })
    }
  }

  const split = () => {
    const at = area.current.selectionStart
    act(async () => {
      const next = await api.post(`${url}/split`, { at, title: `${draft.title}, continued`.slice(0, 200) })
      accept(next)
      onSelect(next.chapters[next.chapters.findIndex((c) => c.id === chapter.id) + 1].id)
      notify('Split into two chapters.')
    })
  }
  const join = () =>
    act(async () => {
      accept(await api.post(`${url}/merge-next`))
      const data = await api.get(url)
      setDraft({ title: data.title, text: data.text })
      notify('Joined with the next chapter.')
    })
  const original = () =>
    act(async () => {
      const before = draft
      const data = await api.post(`${url}/original`)
      setDraft({ title: data.title, text: data.text })
      reload()
      notify('The imported text is back.', { action: 'Undo', onAction: () => edit(before) })
    })

  if (!draft) return <div className="sheet" aria-busy="true" />
  return (
    <div className="sheet">
      {chapter.note && <p className="note">{chapter.note}. Tick it in the list to include it.</p>}
      {chapter.error && <p className="note note-error">{chapter.error}</p>}
      <input className="sheet-title" aria-label="Chapter title" value={draft.title} maxLength={200} onChange={(e) => edit({ title: e.target.value })} />
      <div className="sheet-tools">
        <button className="button" title="Start a new chapter where the cursor is" onClick={split}>
          Split here
        </button>
        <button className="button" onClick={join} disabled={isLast}>
          Join with next
        </button>
        <button className="button" onClick={original} disabled={!chapter.edited}>
          Undo my changes
        </button>
        <span className="hint">
          {plural(draft.text.split(/\s+/).filter(Boolean).length, 'word')}, about {length(chapter.estimate)}
        </span>
        <span className="hint" role="status">{state}</span>
      </div>
      <textarea
        ref={area}
        className="sheet-text"
        aria-label="Chapter text"
        value={draft.text}
        onChange={(e) => edit({ text: e.target.value })}
        spellCheck="true"
      />
    </div>
  )
}

function Report({ report }) {
  const { removed = [], repairs = [], warnings = [] } = report
  if (!removed.length && !repairs.length) return null
  return (
    <details className="report">
      <summary>What changed during import ({plural(removed.length + repairs.length, 'item')})</summary>
      {repairs.map((r) => (
        <p key={r.what}>
          {r.count.toLocaleString()} {r.what}
        </p>
      ))}
      {removed.map((r, i) => (
        <p key={i}>
          <strong>{r.reason}</strong>
          {r.where && ` (${r.where})`}
          <q>{r.text.length > 400 ? `${r.text.slice(0, 400)}…` : r.text}</q>
        </p>
      ))}
      {warnings.length > 0 && <p className="hint">If something here belongs in the book, copy it back into a chapter.</p>}
    </details>
  )
}

function ReadPages({ project, start, busy }) {
  const [languages, setLanguages] = useState([])
  const [language, setLanguage] = useState('eng')
  const notify = useToast()
  useEffect(() => {
    api.get('/reading-languages').then(setLanguages).catch((error) => notify(error.message, { error: true }))
  }, [notify])
  return (
    <section className="read-pages">
      <h2>{project.chapters.length ? 'Some pages are scanned pictures' : 'This book is made of scanned pictures'}</h2>
      <p>
        Sonora can read the words on {plural(project.scanned, 'page')} and find the chapters. It happens on this
        computer. The first time you use a language, Sonora downloads a small file for it.
      </p>
      <div className="read-pages-row">
        <label>
          Language of the book
          <select className="input" value={language} onChange={(e) => setLanguage(e.target.value)}>
            {languages.map((item) => (
              <option key={item.id} value={item.id}>{item.name}</option>
            ))}
          </select>
        </label>
        <button className="button button-main" disabled={busy || !languages.length} onClick={() => start('read', { language })}>
          Read the pages
        </button>
      </div>
      <p className="hint">Reading is slower than opening a normal PDF. You can close this page while it works.</p>
    </section>
  )
}

const MARKS = { ready: 'Narrated', outdated: 'Changed since it was narrated', none: 'Not narrated' }

export default function Manuscript({ book, project, start, busy }) {
  const notify = useToast()
  const linked = window.location.hash.split('/')[4]
  const [picked, setPicked] = useState(linked)
  const [dragged, setDragged] = useState(null)
  const [over, setOver] = useState(null)
  const chapters = project.chapters
  const wanted = linked ?? picked
  const selected = chapters.find((c) => c.id === wanted) ?? chapters.find((c) => c.included) ?? chapters[0]

  const select = (id) => {
    setPicked(id)
    window.history.replaceState(null, '', `#/book/${project.id}/text/${id}`)
  }

  async function run(work) {
    try {
      await work()
    } catch (error) {
      notify(error.message, { error: true })
      book.reload()
    }
  }

  const move = (id, to) =>
    run(async () => {
      const ids = chapters.map((c) => c.id)
      const from = ids.indexOf(id)
      if (from === to || to < 0 || to >= ids.length) return
      ids.splice(to, 0, ...ids.splice(from, 1))
      book.accept({ ...project, chapters: ids.map((x) => chapters.find((c) => c.id === x)) })
      book.accept(await api.put(`/projects/${project.id}/chapters/order`, { ids }))
    })

  const include = (chapter, included) =>
    run(async () => {
      await api.patch(`/projects/${project.id}/chapters/${chapter.id}`, { included })
      await book.reload()
    })

  const add = (body) =>
    run(async () => {
      const made = await api.post(`/projects/${project.id}/chapters`, body)
      await book.reload()
      select(made.id)
    })

  const by = project.author ? `, written by ${project.author}` : ''
  const narrator = project.settings.book.narrator ? `, narrated by ${project.settings.book.narrator}` : ''

  const reader = project.scanned > 0 && <ReadPages project={project} start={start} busy={busy} />
  if (!chapters.length && reader) return <div className="wrap page">{reader}</div>
  const included = chapters.filter((c) => c.included).length
  return (
    <div className="wrap">
      <header className="step-head">
        <h2>Check the chapters</h2>
        <p>
          Sonora will read {plural(included, 'chapter')} aloud. Untick anything you don't want to hear, and click a chapter to see or change its words.
        </p>
      </header>
    <div className="manuscript">
      <aside className="chapters">
        {project.report.warnings?.map((warning) => (
          <p key={warning} className="note">{warning}</p>
        ))}
        {reader}
        {project.report.read && (
          <p className="note">
            Sonora read this book from {plural(project.report.read.pages, 'scanned page')}. Look through the text, because some letters may be wrong.
          </p>
        )}
        <ol aria-label="Chapters">
          {chapters.map((chapter, index) => (
            <li
              key={chapter.id}
              className={`${chapter.id === selected?.id ? 'selected' : ''} ${chapter.included ? '' : 'left-out'} ${over === index ? 'drop-here' : ''}`}
              onDragOver={(e) => {
                if (dragged) {
                  e.preventDefault()
                  setOver(index)
                }
              }}
              onDrop={(e) => {
                e.preventDefault()
                if (dragged) move(dragged, index)
                setDragged(null)
                setOver(null)
              }}
            >
              <span
                className="grip"
                draggable
                aria-hidden="true"
                onDragStart={(e) => {
                  e.dataTransfer.effectAllowed = 'move'
                  setDragged(chapter.id)
                }}
                onDragEnd={() => {
                  setDragged(null)
                  setOver(null)
                }}
              >
                <GripVertical size={16} />
              </span>
              <input type="checkbox" checked={chapter.included} aria-label={`Include ${chapter.title}`} onChange={(e) => include(chapter, e.target.checked)} />
              <button className="chapter-name" aria-current={chapter.id === selected?.id ? 'true' : undefined} onClick={() => select(chapter.id)}>
                {chapter.title || 'Untitled'}
              </button>
              {chapter.included && (
                <i className={`dot dot-${chapter.error && chapter.state !== 'ready' ? 'error' : chapter.state}`} title={chapter.error || MARKS[chapter.state]} />
              )}
              {chapter.id === selected?.id && (
                <span className="movers">
                  <button className="icon-button" aria-label={`Move ${chapter.title} up`} disabled={!index} onClick={() => move(chapter.id, index - 1)}>
                    <ArrowUp size={15} />
                  </button>
                  <button className="icon-button" aria-label={`Move ${chapter.title} down`} disabled={index === chapters.length - 1} onClick={() => move(chapter.id, index + 1)}>
                    <ArrowDown size={15} />
                  </button>
                </span>
              )}
            </li>
          ))}
        </ol>
        <div className="chapter-actions">
          <button className="button" onClick={() => add({ title: 'New chapter', position: chapters.length })}>
            <Plus size={16} /> Chapter
          </button>
          <button className="button" onClick={() => add({ title: 'Opening credits', text: `This is ${project.title}${by}${narrator}.`, credits: true, position: 0 })}>
            <Plus size={16} /> Spoken opening
          </button>
          <button className="button" onClick={() => add({ title: 'Closing credits', text: `This has been ${project.title}${by}${narrator}. Thank you for listening.`, credits: true, position: chapters.length })}>
            <Plus size={16} /> Spoken ending
          </button>
        </div>
        <Report report={project.report} />
      </aside>
      {selected && (
        <Editor
          key={selected.id}
          project={project}
          chapter={selected}
          isLast={selected.id === chapters.at(-1).id}
          accept={book.accept}
          reload={book.reload}
          onSelect={select}
        />
      )}
    </div>
    </div>
  )
}
