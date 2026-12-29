import { useState } from 'react'
import { Play, Plus, Square, X } from 'lucide-react'
import { api } from '../api'
import { plural } from '../format'
import { Check, Slider } from '../ui/controls'
import { useToast } from '../ui/toast'
import { VoiceButton } from '../ui/VoicePicker'
import { usePreview } from '../ui/voices'

const signed = (unit) => (n) => (n > 0 ? `+${n}${unit}` : `${n}${unit}`)

function VoiceSettings({ value, onChange }) {
  const [playing, listen] = usePreview()
  const online = value.voice.startsWith('edge:')
  return (
    <>
      <Slider label="Speed" min={-50} max={50} step={5} value={value.rate} show={signed('%')} onChange={(rate) => onChange({ rate })} />
      <Slider
        label="Pitch"
        min={-50}
        max={50}
        step={5}
        value={value.pitch}
        show={signed(' Hz')}
        disabled={!online}
        hint={online ? undefined : "This voice can't change pitch."}
        onChange={(pitch) => onChange({ pitch })}
      />
      <button className="button" onClick={() => listen(value.voice, { rate: value.rate, pitch: value.pitch })}>
        {playing ? <Square size={15} fill="currentColor" /> : <Play size={15} fill="currentColor" />}
        {playing ? 'Stop' : 'Hear a sample'}
      </button>
    </>
  )
}

function Cast({ project, cast, onChange }) {
  const [found, setFound] = useState(null)
  const notify = useToast()
  const narrator = project.settings.narration
  const names = new Set(cast.map((m) => m.name.toLowerCase()))
  const add = (name) => onChange([...cast, { name, voice: narrator.voice, rate: 0, pitch: 0 }])
  const update = (index, fields) => onChange(cast.map((m, i) => (i === index ? { ...m, ...fields } : m)))
  const find = () =>
    api
      .get(`/projects/${project.id}/cast-suggestions`)
      .then(setFound)
      .catch((error) => notify(error.message, { error: true }))

  return (
    <section>
      <h2>Characters</h2>
      <p className="lead">
        Give a character their own voice. Sonora uses it for quotes the text attributes to them, like "Hello," said Anna. For other lines,
        start the paragraph with the name in brackets: [Anna] "Hello."
      </p>
      <ul className="rows">
        {cast.map((member, index) => (
          <li key={index} className="row cast-row">
            <input className="input" aria-label="Character name" value={member.name} maxLength={80} onChange={(e) => e.target.value && update(index, { name: e.target.value })} />
            <VoiceButton label={`Voice for ${member.name}`} value={member.voice} onChange={(voice) => update(index, { voice })} />
            <button className="icon-button" aria-label={`Remove ${member.name}`} onClick={() => onChange(cast.filter((_, i) => i !== index))}>
              <X size={18} />
            </button>
          </li>
        ))}
      </ul>
      <div className="button-row">
        <button className="button" onClick={() => add(`Character ${cast.length + 1}`)}>
          <Plus size={16} /> Add a character
        </button>
        <button className="button" onClick={find}>
          Find characters in the text
        </button>
      </div>
      {found && (
        <div className="button-row">
          {found.filter((f) => !names.has(f.name.toLowerCase())).map((f) => (
            <button key={f.name} className="chip" onClick={() => add(f.name)}>
              <Plus size={14} /> {f.name} <small>{plural(f.lines, 'line')}</small>
            </button>
          ))}
          {!found.length && <p className="hint">No one is named as speaking at least twice.</p>}
        </div>
      )}
    </section>
  )
}

function Pronunciations({ items, onChange }) {
  const [find, setFind] = useState('')
  const [say, setSay] = useState('')
  return (
    <section>
      <h2>Pronunciation</h2>
      <p className="lead">When a name or word is read wrongly, spell it the way it should sound.</p>
      <ul className="rows">
        {items.map((item, index) => (
          <li key={index} className="row">
            <span>
              <strong>{item.find}</strong> is read as <strong>{item.say || 'nothing'}</strong>
            </span>
            <button className="icon-button" aria-label={`Remove ${item.find}`} onClick={() => onChange(items.filter((_, i) => i !== index))}>
              <X size={18} />
            </button>
          </li>
        ))}
      </ul>
      <form
        className="row"
        onSubmit={(e) => {
          e.preventDefault()
          if (!find.trim()) return
          onChange([...items.filter((i) => i.find.toLowerCase() !== find.trim().toLowerCase()), { find: find.trim(), say: say.trim() }])
          setFind('')
          setSay('')
        }}
      >
        <input className="input" aria-label="Word in the text" placeholder="Word in the text" maxLength={100} value={find} onChange={(e) => setFind(e.target.value)} />
        <input className="input" aria-label="How to say it" placeholder="How to say it" maxLength={200} value={say} onChange={(e) => setSay(e.target.value)} />
        <button className="button">Add</button>
      </form>
    </section>
  )
}

function ChapterVoices({ project, reload }) {
  const notify = useToast()
  const set = (chapter, fields) =>
    api
      .patch(`/projects/${project.id}/chapters/${chapter.id}`, { settings: { ...chapter.settings, ...fields } })
      .then(reload)
      .catch((error) => notify(error.message, { error: true }))
  return (
    <section>
      <h2>Different voice for one chapter</h2>
      <ul className="rows">
        {project.chapters.filter((c) => c.included).map((chapter) => (
          <li key={chapter.id} className="row cast-row">
            <span>{chapter.title}</span>
            <VoiceButton label={`Voice for ${chapter.title}`} placeholder="Same as the book" value={chapter.settings.voice} onChange={(voice) => set(chapter, { voice })} />
            {chapter.settings.voice ? (
              <button className="icon-button" aria-label={`Use the book's voice for ${chapter.title}`} onClick={() => set(chapter, { voice: null })}>
                <X size={18} />
              </button>
            ) : (
              <span />
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}

export default function VoicesTab({ book, project }) {
  const { narration, cast, pronunciations } = project.settings
  const set = (fields) => book.changeSettings('narration', fields)
  return (
    <div className="page page-narrow sections">
      <section>
        <h2>Narrator</h2>
        <VoiceButton label="Narrator's voice" value={narration.voice} onChange={(voice) => set({ voice })} />
        <VoiceSettings value={narration} onChange={set} />
        <Check label="Read chapter titles aloud" checked={narration.speak_titles} onChange={(speak_titles) => set({ speak_titles })} />
      </section>
      <Cast project={project} cast={cast} onChange={(next) => book.changeSettings('cast', next)} />
      <Pronunciations items={pronunciations} onChange={(next) => book.changeSettings('pronunciations', next)} />
      <ChapterVoices project={project} reload={book.reload} />
    </div>
  )
}
