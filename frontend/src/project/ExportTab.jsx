import { useState } from 'react'
import { api } from '../api'
import { plural } from '../format'
import { Check, FileButton, Text } from '../ui/controls'
import { useToast } from '../ui/toast'
import { useExports } from './exports'
import { Files } from './Files'
import { Rights } from './Rights'

const FORMATS = [
  ['m4b', 'One audiobook file (M4B)', 'Has a chapter list and cover. Best for Apple Books and most audiobook apps.'],
  ['mp3', 'One MP3', 'Plays anywhere. Has a chapter list and cover.'],
  ['chapters_mp3', 'One MP3 for each chapter', 'What most audiobook stores ask for.'],
  ['aac', 'One AAC file', ''],
  ['wav', 'One WAV file', 'Uncompressed, for editing. Very large.'],
  ['chapters_wav', 'One WAV for each chapter', 'Uncompressed, for editing. Very large.'],
]

export default function ExportTab({ book, project, start, busy }) {
  const [formats, setFormats] = useState(['m4b', 'chapters_mp3'])
  const notify = useToast()
  const exports = useExports(project, 'audio', book.jobs)
  const details = project.settings.book
  const set = (key) => (value) => book.changeSettings('book', { [key]: value })
  const cover = (work) => work.then(book.accept).catch((error) => notify(error.message, { error: true }))
  const waiting = project.chapters.filter((c) => c.included && c.state !== 'ready').length
  const reason = waiting
    ? `${plural(waiting, 'chapter')} still ${waiting === 1 ? 'needs' : 'need'} narrating.`
    : !project.settings.rights
      ? 'Choose what right you have to this book.'
      : !formats.length
        ? 'Choose at least one format.'
        : ''

  return (
    <div className="page page-narrow sections">
      <section>
        <h2>Book details</h2>
        <div className="details">
          <div className="cover-edit">
            <img src={project.cover} alt="Cover" width="220" height="220" />
            <FileButton accept="image/*" onFile={(f) => cover(api.upload('PUT', `/projects/${project.id}/assets/cover`, f))}>
              Use my own cover
            </FileButton>
            {project.settings.assets.cover && (
              <button className="button" onClick={() => cover(api.delete(`/projects/${project.id}/assets/cover`))}>
                Go back to Sonora's cover
              </button>
            )}
          </div>
          <div className="form-grid">
            <Text label="Title" value={project.title} maxLength={200} onChange={(title) => title.trim() && book.change({ title })} />
            <Text label="Author" value={project.author} maxLength={200} onChange={(author) => book.change({ author })} />
            <Text label="Narrator" value={details.narrator} maxLength={200} onChange={set('narrator')} />
            <Text label="Publisher" value={details.publisher} maxLength={200} onChange={set('publisher')} />
            <Text label="Year" value={details.year} maxLength={20} onChange={set('year')} />
            <Text label="Genre" value={details.genre} maxLength={100} onChange={set('genre')} />
            <Text label="Copyright" value={details.copyright} maxLength={300} onChange={set('copyright')} />
            <Text label="Description" multiline value={details.description} maxLength={4000} onChange={set('description')} />
          </div>
        </div>
      </section>
      <Rights book={book} project={project} />
      <section>
        <h2>Formats</h2>
        {FORMATS.map(([id, label, hint]) => (
          <Check key={id} label={label} hint={hint} checked={formats.includes(id)} onChange={(on) => setFormats(on ? [...formats, id] : formats.filter((f) => f !== id))} />
        ))}
        <div className="button-row">
          <button className="button button-main" disabled={busy || Boolean(reason)} onClick={() => start('export', { formats })}>
            Export
          </button>
          {reason && <span className="hint">{reason}</span>}
        </div>
      </section>
      <Files project={project} group="audio" data={exports} />
    </div>
  )
}
