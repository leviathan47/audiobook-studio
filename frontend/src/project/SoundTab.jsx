import { useState } from 'react'
import { api } from '../api'
import { Choice, FileButton, Slider } from '../ui/controls'
import { useToast } from '../ui/toast'

const seconds = (n) => `${n.toFixed(n % 1 ? 2 : 0).replace(/0$/, n % 1 ? '' : '0')} s`
const SLOTS = [
  ['intro', 'Opening music', 'Plays once, before the first chapter.'],
  ['outro', 'Closing music', 'Plays once, after the last chapter.'],
  ['ambience', 'Background ambience', 'Repeats quietly under every chapter. Leave it out for audiobook stores.'],
]

function MusicSlot({ project, accept, slot, title, hint }) {
  const [busy, setBusy] = useState(false)
  const notify = useToast()
  const file = project.settings.assets[slot]
  const url = `/projects/${project.id}/assets/${slot}`
  const run = async (work) => {
    setBusy(true)
    try {
      accept(await work())
    } catch (error) {
      notify(error.message, { error: true })
    }
    setBusy(false)
  }
  return (
    <li className="music">
      <div>
        <strong>{title}</strong>
        <p className="hint">{hint}</p>
      </div>
      {file && <audio controls preload="none" src={`/api${url}?v=${file}`} aria-label={title} />}
      <div className="button-row">
        <FileButton accept="audio/*" disabled={busy} onFile={(f) => run(() => api.upload('PUT', url, f))}>
          {busy ? 'Adding' : file ? 'Replace' : 'Add a file'}
        </FileButton>
        {file && (
          <button className="button" disabled={busy} onClick={() => run(() => api.delete(url))}>
            Remove
          </button>
        )}
      </div>
    </li>
  )
}

export default function SoundTab({ book, project }) {
  const { audio } = project.settings
  const set = (fields) => book.changeSettings('audio', fields)
  return (
    <div className="page page-narrow sections">
      <section>
        <h2>Volume</h2>
        <Choice
          legend="Where will people listen?"
          name="loudness"
          value={audio.loudness}
          onChange={(loudness) => set({ loudness })}
          options={[
            { value: 'audiobook', label: 'Audiobook apps and stores', hint: 'Average between -23 and -18 dB, peaks under -3 dB.' },
            { value: 'online', label: 'YouTube and podcasts', hint: 'Louder, at -16 LUFS.' },
          ]}
        />
      </section>
      <section>
        <h2>Pauses</h2>
        <Slider label="After a chapter title" min={0} max={5} step={0.1} value={audio.title_pause} show={seconds} onChange={(v) => set({ title_pause: v })} />
        <Slider label="Between paragraphs" min={0} max={2} step={0.05} value={audio.paragraph_pause} show={seconds} onChange={(v) => set({ paragraph_pause: v })} />
        <Slider label="At a scene break" min={0} max={6} step={0.1} value={audio.scene_pause} show={seconds} onChange={(v) => set({ scene_pause: v })} />
        <Slider label="Between chapters" min={0} max={10} step={0.5} value={audio.chapter_gap} show={seconds} onChange={(v) => set({ chapter_gap: v })} />
        <p className="hint">Changing a pause doesn't record anything again. Sonora only rebuilds the chapters.</p>
      </section>
      <section>
        <h2>Music and ambience</h2>
        <p className="lead">Use only music you made or have a licence for.</p>
        <ul className="rows">
          {SLOTS.map(([slot, title, hint]) => (
            <MusicSlot key={slot} project={project} accept={book.accept} slot={slot} title={title} hint={hint} />
          ))}
        </ul>
        {project.settings.assets.ambience && (
          <Slider label="Ambience volume" min={-50} max={-6} value={audio.ambience_db} show={(n) => `${n} dB`} onChange={(v) => set({ ambience_db: v })} />
        )}
      </section>
    </div>
  )
}
