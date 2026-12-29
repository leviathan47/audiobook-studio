import { useEffect, useState } from 'react'
import { BookOpen, Copy, Download, Film, Headphones, Paint, Store, Tick } from '../ui/icons'
import { api } from '../api'
import { bytes, plural } from '../format'
import { Check, Choice, Dialog, FileButton, Text } from '../ui/controls'
import { Fold } from '../ui/Fold'
import { useToast } from '../ui/toast'
import { fileUrl, useExports } from './exports'
import ScenePanel from './ScenePanel'

const PLACES = [
  { id: 'phone', icon: Headphones, title: 'To listen to', text: 'One audiobook file with chapters and a cover, for your phone or computer.' },
  { id: 'store', icon: Store, title: 'For audiobook stores', text: 'One MP3 for each chapter, the way most stores ask for it.' },
  { id: 'youtube', icon: Film, title: 'For YouTube', text: 'A video with subtitles, a thumbnail, and the title and description to paste.' },
]
const FORMATS = { phone: 'm4b', store: 'chapters_mp3' }
const MORE = [
  ['mp3', 'The whole book as one MP3', 'Plays on anything.'],
  ['aac', 'The whole book as one AAC file', ''],
  ['wav', 'The whole book as WAV', 'For editing. Very large.'],
  ['chapters_wav', 'One WAV for each chapter', 'For editing. Very large.'],
]
const RIGHTS = [
  { value: 'own', label: 'I wrote it, or I own the rights' },
  { value: 'public_domain', label: 'It is old enough to be free for everyone (public domain)', hint: 'The rules differ between countries, so check the ones where you will share it.' },
  { value: 'licensed', label: 'The owner gave me permission' },
]

const about = (seconds, kilobits) => bytes((seconds * kilobits * 1000) / 8)

/** What each size means for this book. */
const sizes = (seconds) => [
  { value: 'best', label: 'Best quality', hint: `An audiobook of about ${about(seconds, 96)}.` },
  { value: 'small', label: 'Smaller', hint: `About ${about(seconds, 64)}. Most people won't hear a difference.` },
  { value: 'smallest', label: 'Smallest', hint: `About ${about(seconds, 40)}. The voice stays clear, but sounds a little less full.` },
]

function CopyButton({ text, children }) {
  const [copied, setCopied] = useState(false)
  const notify = useToast()
  return (
    <button
      className="button"
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text)
          setCopied(true)
          setTimeout(() => setCopied(false), 2000)
        } catch {
          notify("The browser didn't allow copying. Open the text file below instead.", { error: true })
        }
      }}
    >
      {copied ? <Tick size={16} /> : <Copy size={16} />} {copied ? 'Copied' : children}
    </button>
  )
}

function PaintingPicker({ value, onPick }) {
  const [paintings, setPaintings] = useState(null)
  const notify = useToast()
  const show = () => api.get('/paintings').then(setPaintings).catch((error) => notify(error.message, { error: true }))
  return (
    <>
      <button className="button" onClick={show}><Paint size={18} /> Choose a painting</button>
      {paintings && (
        <Dialog title="Choose a painting" onClose={() => setPaintings(null)} wide>
          <ul className="paintings">
            {paintings.map((p) => (
              <li key={p.id}>
                <button aria-pressed={p.id === value} onClick={() => { onPick(p.id); setPaintings(null) }}>
                  <img src={`/api/paintings/${p.id}`} alt="" loading="lazy" style={{ objectPosition: `${p.focus[0] * 100}% ${p.focus[1] * 100}%` }} />
                  <strong>{p.title}</strong>
                  <span>{p.artist}, {p.year}</span>
                </button>
              </li>
            ))}
          </ul>
        </Dialog>
      )}
    </>
  )
}

const zip = (project, group) => `/api/projects/${project.id}/exports/${group}/zip`

function Finished({ project, audio, video, preview }) {
  const book = audio?.files.find((f) => f.name.endsWith('.m4b'))
  const chapters = audio?.files.filter((f) => f.name.startsWith('Chapters (MP3)')) ?? []
  const film = video?.files.find((f) => f.name === 'video.mp4')
  if (!audio?.files.length && !video?.files.length) return null
  return (
    <section className="finished">
      <h2>Your audiobook is ready</h2>
      <ul>
        {book && (
          <li>
            <Headphones size={28} />
            <span><strong>Your audiobook</strong><small>One file, {bytes(book.bytes)}. Opens in Apple Books, VLC and most audiobook apps.</small></span>
            <a className="button button-main" href={fileUrl(project, 'audio', book.name)} download><Download size={17} /> Download</a>
          </li>
        )}
        {chapters.length > 0 && (
          <li>
            <Store size={28} />
            <span><strong>Files for audiobook stores</strong><small>{plural(chapters.length, 'chapter')} as MP3, and the cover.</small></span>
            <a className="button button-main" href={zip(project, 'audio')} download><Download size={17} /> Download all</a>
          </li>
        )}
        {video?.files.length > 0 && (
          <li>
            <Film size={28} />
            <span><strong>Your YouTube kit</strong><small>{film ? `The video (${bytes(film.bytes)}), subtitles, thumbnail and text.` : 'Subtitles, thumbnail and text.'}</small></span>
            <a className="button button-main" href={zip(project, 'publish')} download><Download size={17} /> Download all</a>
          </li>
        )}
      </ul>
      {film && (
        <div className="film">
          <video controls preload="metadata" poster={`${fileUrl(project, 'publish', 'thumbnail.jpg')}?inline=true&v=${video.created}`} src={`${fileUrl(project, 'publish', 'video.mp4')}?inline=true&v=${video.created}`} />
          {preview && (
            <div>
              <h3>When you upload it</h3>
              <p>Sonora never uploads anything. Copy these into YouTube yourself.</p>
              <div className="button-row">
                <CopyButton text={preview.title}>Copy title</CopyButton>
                <CopyButton text={preview.description}>Copy description</CopyButton>
                <CopyButton text={preview.tags}>Copy tags</CopyButton>
              </div>
              {preview.notes.map((note) => <p key={note} className="hint">{note}</p>)}
            </div>
          )}
        </div>
      )}
      <details className="every-file">
        <summary>See every file</summary>
        <ul>
          {[['audio', audio], ['publish', video]].flatMap(([group, data]) =>
            (data?.files ?? []).map((file) => (
              <li key={group + file.name}>
                <a href={fileUrl(project, group, file.name)} download>{file.name}</a> <span>{bytes(file.bytes)}</span>
              </li>
            )),
          )}
        </ul>
      </details>
    </section>
  )
}

export default function FinishTab({ book, project, start, busy }) {
  const [places, setPlaces] = useState(['phone'])
  const [more, setMore] = useState([])
  const [preview, setPreview] = useState(null)
  const notify = useToast()
  const audio = useExports(project, 'audio', book.jobs)
  const video = useExports(project, 'publish', book.jobs)
  const details = project.settings.book
  const own = project.settings.publish
  const set = (key) => (value) => book.changeSettings('book', { [key]: value })
  const setOwn = (key) => (value) => book.changeSettings('publish', { [key]: value })
  const cover = (work) => work.then(book.accept).catch((error) => notify(error.message, { error: true }))
  const waiting = project.chapters.filter((c) => c.included && c.state !== 'ready').length
  const flip = (list, id) => (list.includes(id) ? list.filter((x) => x !== id) : [...list, id])

  const animating = book.active.some((job) => job.type === 'animate')
  const scene = <ScenePanel project={project} jobs={book.jobs} start={start} use={own.moving} onUse={setOwn('moving')} />

  useEffect(() => {
    let current = true
    api.get(`/projects/${project.id}/publishing`).then((data) => current && setPreview(data)).catch(() => {})
    return () => {
      current = false
    }
  }, [project.id, project.updated_at, project.ready])

  if (waiting || !project.chapters.length) {
    return (
      <div className="page">
        <header className="step-head">
          <h2>Almost there</h2>
          <p>{waiting ? `${plural(waiting, 'chapter')} still ${waiting === 1 ? 'has' : 'have'} to be read aloud first.` : 'This book has no chapters yet.'}</p>
        </header>
        <a className="button button-main" href={`#/book/${project.id}/${waiting ? 'listen' : 'text'}`}>Go back to {waiting ? 'Listen' : 'Text'}</a>
        {project.chapters.length > 0 && scene}
      </div>
    )
  }

  const formats = [...places.map((p) => FORMATS[p]).filter(Boolean), ...more]
  const reason = !places.length && !more.length ? 'Choose where it is going first.' : !project.settings.rights ? 'Answer the question above first.'
    : animating && places.includes('youtube') ? 'The animation is still being made. Wait for it, or untick YouTube.' : ''
  const make = () => {
    const jobs = []
    if (formats.length) jobs.push(['export', { formats }])
    if (places.includes('youtube')) jobs.push(['publish', { video: true }])
    start(...jobs)
    window.scrollTo({ top: 0, behavior: 'smooth' })
  }

  return (
    <div className="page">
      {!busy && <Finished project={project} audio={audio} video={video} preview={preview} />}
      <header className="step-head">
        <h2>{audio?.files.length || video?.files.length ? 'Make it again, or for somewhere else' : 'Where is it going?'}</h2>
        <p>Pick as many as you like.</p>
      </header>
      <ul className="places">
        {PLACES.map(({ id, icon: Icon, title, text }) => (
          <li key={id}>
            <label className={places.includes(id) ? 'place place-on' : 'place'}>
              <input type="checkbox" checked={places.includes(id)} onChange={() => setPlaces(flip(places, id))} />
              <Icon size={38} />
              <strong>{title}</strong>
              <span>{text}</span>
            </label>
          </li>
        ))}
      </ul>

      {places.includes('youtube') && scene}

      <section className="book-details">
        <div className="cover-edit">
          <strong>Cover</strong>
          {!project.settings.assets.cover && (
            <PaintingPicker value={project.look.painting} onPick={(painting) => book.changeSettings('painting', painting)} />
          )}
          <FileButton accept="image/*" onFile={(f) => cover(api.upload('PUT', `/projects/${project.id}/assets/cover`, f))}>Use my own picture</FileButton>
          {project.settings.assets.cover && (
            <button className="button" onClick={() => cover(api.delete(`/projects/${project.id}/assets/cover`))}>Use a painting instead</button>
          )}
        </div>
        <div className="stack">
          <Text label="Title" value={project.title} maxLength={200} onChange={(title) => title.trim() && book.change({ title })} />
          <Text label="Author" value={project.author} maxLength={200} onChange={(author) => book.change({ author })} />
          <Choice legend="Are you allowed to make an audiobook of it?" name="rights" value={project.settings.rights} onChange={(rights) => book.changeSettings('rights', rights)} options={RIGHTS} />
        </div>
      </section>

      <div className="folds">
        <Fold title="More about the book" now={details.description ? 'Description added' : 'Description, narrator, year'}>
          <Text label="Description" multiline value={details.description} maxLength={4000} onChange={set('description')} />
          <div className="form-grid">
            <Text label="Narrator" value={details.narrator} maxLength={200} onChange={set('narrator')} />
            <Text label="Publisher" value={details.publisher} maxLength={200} onChange={set('publisher')} />
            <Text label="Year" value={details.year} maxLength={20} onChange={set('year')} />
            <Text label="Genre" value={details.genre} maxLength={100} onChange={set('genre')} />
            <Text label="Copyright" value={details.copyright} maxLength={300} onChange={set('copyright')} />
          </div>
        </Fold>
        {places.includes('youtube') && (
          <Fold title="YouTube title and description" now={own.title || own.description ? 'Your own words' : 'Written for you'}>
            <Text label="Video title" value={own.title} placeholder={preview?.title} maxLength={300} onChange={setOwn('title')} />
            <Text label="Description" multiline value={own.description} placeholder="A few sentences about the book. Chapter times and credits are added for you." maxLength={8000} onChange={setOwn('description')} />
            <Text label="Tags, separated by commas" value={own.tags} placeholder={preview?.tags} maxLength={1000} onChange={setOwn('tags')} />
            <Check label="Say that the voice is computer-generated" checked={own.mention_ai} onChange={setOwn('mention_ai')} />
          </Fold>
        )}
        <Fold title="Other kinds of file" now={more.length ? plural(more.length, 'more kind') : 'MP3, AAC or WAV'}>
          {MORE.map(([id, label, hint]) => (
            <Check key={id} label={label} hint={hint} checked={more.includes(id)} onChange={() => setMore(flip(more, id))} />
          ))}
        </Fold>
      </div>

      <section className="file-size">
        <Choice legend="How large may the files be?" name="size" value={project.settings.size} onChange={(size) => book.changeSettings('size', size)} options={sizes(project.duration)} />
        <p className="hint">Videos get smaller too. MP3s for audiobook stores and WAV files stay the same, because stores refuse smaller ones.</p>
      </section>

      <div className="make">
        <button className="button button-main button-big" disabled={busy || Boolean(reason)} onClick={make}>
          <BookOpen size={20} /> {busy ? 'Working on it' : 'Make my files'}
        </button>
        {reason && <span className="hint">{reason}</span>}
      </div>
    </div>
  )
}
