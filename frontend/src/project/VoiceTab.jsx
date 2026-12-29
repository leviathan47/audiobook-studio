import { useState } from 'react'
import { Close, Play, Plus, Stop, Tick } from '../ui/icons'
import { api } from '../api'
import { plural } from '../format'
import { Check, Choice, FileButton, Slider } from '../ui/controls'
import { Fold } from '../ui/Fold'
import { useToast } from '../ui/toast'
import { VoiceBrowser, VoiceButton } from '../ui/VoicePicker'
import { Dialog } from '../ui/controls'
import { describe, isSlow, starters, usePreview, useVoices } from '../ui/voices'

function VoiceTile({ voice, chosen, playing, onListen, onPick }) {
  return (
    <li className={`voice-tile ${chosen ? 'voice-chosen' : ''}`}>
      <button className="voice-play" aria-label={playing ? `Stop ${voice.name}` : `Listen to ${voice.name}`} onClick={onListen}>
        <i /><i /><i />
        {playing ? <Stop size={22} weight="fill" /> : <Play size={24} weight="fill" />}
      </button>
      <strong>{voice.name}</strong>
      <span>{describe(voice)}</span>
      <button className={`button ${chosen ? 'button-chosen' : ''}`} aria-pressed={chosen} aria-label={chosen ? `${voice.name} is chosen` : `Choose ${voice.name}`} onClick={onPick}>
        {chosen ? <><Tick size={17} weight="bold" /> Chosen</> : 'Choose'}
      </button>
    </li>
  )
}

function Cast({ project, cast, onChange, sample }) {
  const [found, setFound] = useState(null)
  const notify = useToast()
  const names = new Set(cast.map((m) => m.name.toLowerCase()))
  const add = (name) => onChange([...cast, { name, voice: project.settings.narration.voice, rate: 0, pitch: 0 }])
  const update = (index, fields) => onChange(cast.map((m, i) => (i === index ? { ...m, ...fields } : m)))
  const find = () =>
    api.get(`/projects/${project.id}/cast-suggestions`).then(setFound).catch((error) => notify(error.message, { error: true }))
  return (
    <>
      <p>
        When the book says who is talking, like "Hello," said Anna, that character's lines are read in their own voice. For any other line,
        put the name in front of it in the text: [Anna] "Hello."
      </p>
      <ul className="rows">
        {cast.map((member, index) => (
          <li key={index} className="cast-row">
            <input className="input" aria-label="Character name" value={member.name} maxLength={80} onChange={(e) => e.target.value && update(index, { name: e.target.value })} />
            <VoiceButton label={`Voice for ${member.name}`} value={member.voice} sample={sample} onChange={(voice) => update(index, { voice })} />
            <button className="icon-button" aria-label={`Remove ${member.name}`} onClick={() => onChange(cast.filter((_, i) => i !== index))}>
              <Close size={18} />
            </button>
          </li>
        ))}
      </ul>
      <div className="button-row">
        <button className="button button-main" onClick={find}>Find the characters for me</button>
        <button className="button" onClick={() => add(`Character ${cast.length + 1}`)}>
          <Plus size={16} /> Add one myself
        </button>
      </div>
      {found && (
        <div className="button-row">
          {found.filter((f) => !names.has(f.name.toLowerCase())).map((f) => (
            <button key={f.name} className="chip" onClick={() => add(f.name)}>
              <Plus size={14} /> {f.name} <small>{plural(f.lines, 'line')}</small>
            </button>
          ))}
          {!found.length && <p className="hint">Sonora found nobody who speaks at least twice.</p>}
        </div>
      )}
    </>
  )
}

function Pronunciations({ items, onChange }) {
  const [find, setFind] = useState('')
  const [say, setSay] = useState('')
  return (
    <>
      <p>If a name or word comes out wrong, spell it the way it should sound.</p>
      <ul className="rows">
        {items.map((item, index) => (
          <li key={index} className="row">
            <span><strong>{item.find}</strong> is said as <strong>{item.say || 'nothing'}</strong></span>
            <button className="icon-button" aria-label={`Remove ${item.find}`} onClick={() => onChange(items.filter((_, i) => i !== index))}>
              <Close size={18} />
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
        <input className="input" aria-label="Word in the book" placeholder="Word in the book" maxLength={100} value={find} onChange={(e) => setFind(e.target.value)} />
        <input className="input" aria-label="How to say it" placeholder="How to say it" maxLength={200} value={say} onChange={(e) => setSay(e.target.value)} />
        <button className="button">Add</button>
      </form>
    </>
  )
}

function ChapterVoices({ project, reload, sample }) {
  const notify = useToast()
  const set = (chapter, voice) =>
    api
      .patch(`/projects/${project.id}/chapters/${chapter.id}`, { settings: { ...chapter.settings, voice } })
      .then(reload)
      .catch((error) => notify(error.message, { error: true }))
  return (
    <ul className="rows">
      {project.chapters.filter((c) => c.included).map((chapter) => (
        <li key={chapter.id} className="cast-row">
          <span>{chapter.title}</span>
          <VoiceButton label={`Voice for ${chapter.title}`} placeholder="Same as the book" value={chapter.settings.voice} sample={sample} onChange={(voice) => set(chapter, voice)} />
          {chapter.settings.voice ? (
            <button className="icon-button" aria-label={`Use the book's voice for ${chapter.title}`} onClick={() => set(chapter, null)}>
              <Close size={18} />
            </button>
          ) : <span />}
        </li>
      ))}
    </ul>
  )
}

const MUSIC = [
  ['intro', 'Opening music', 'Plays once, before the first chapter.'],
  ['outro', 'Closing music', 'Plays once, after the last chapter.'],
  ['ambience', 'Background sound', 'Repeats quietly under the whole book. Audiobook stores usually refuse this.'],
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
        {file && <button className="button" disabled={busy} onClick={() => run(() => api.delete(url))}>Remove</button>}
      </div>
    </li>
  )
}

const seconds = (n) => `${Number(n.toFixed(2))} sec`
const pace = (n) => (n === 0 ? 'Normal' : n > 0 ? `${n}% faster` : `${-n}% slower`)
const tone = (n) => (n === 0 ? 'Normal' : n > 0 ? 'Higher' : 'Deeper')

export default function VoiceTab({ book, project }) {
  const voices = useVoices()
  const [playing, listen] = usePreview()
  const [all, setAll] = useState(false)
  const { narration, cast, pronunciations, audio, assets } = project.settings
  const set = (fields) => book.changeSettings('narration', fields)
  const setAudio = (fields) => book.changeSettings('audio', fields)
  const language = (project.language || 'en').slice(0, 2).toLowerCase()
  // Try the voice on the book's own first words, if it speaks that language.
  const sample = (voice) => ({
    rate: narration.rate, pitch: narration.pitch,
    text: voice.locale.toLowerCase().startsWith(language) ? project.opening : '',
  })
  const chosen = voices.find((v) => v.id === narration.voice)
  const ownVoices = project.chapters.filter((c) => c.settings.voice).length
  const music = MUSIC.filter(([slot]) => assets[slot]).length

  return (
    <div className="page">
      <header className="step-head">
        <h2>Who should read it?</h2>
        <p>Press play to hear each voice read the beginning of your book.</p>
      </header>
      <ul className="voice-tiles">
        {starters(voices, project.language, narration.voice).map((voice) => (
          <VoiceTile
            key={voice.id}
            voice={voice}
            chosen={voice.id === narration.voice}
            playing={playing === voice.id}
            onListen={() => listen(voice.id, sample(voice))}
            onPick={() => set({ voice: voice.id })}
          />
        ))}
      </ul>
      {chosen && isSlow(chosen) && (
        <p className="slow-voice">{chosen.name} takes much longer than most voices. For a long book, a voice without "multilingual" in its name is finished far sooner.</p>
      )}
      <button className="button" onClick={() => setAll(true)}>See all {voices.length || ''} voices</button>
      {all && (
        <Dialog title="Choose a voice" onClose={() => setAll(false)} wide>
          <VoiceBrowser value={narration.voice} sample={sample} onPick={(voice) => { set({ voice }); setAll(false) }} />
        </Dialog>
      )}

      <div className="folds">
        <h2>Extras, if you want them</h2>
        <Fold title="Speed and tone" now={narration.rate || narration.pitch ? [pace(narration.rate), tone(narration.pitch)].join(', ') : 'Normal'}>
          <Slider label="Speed" min={-50} max={50} step={5} value={narration.rate} show={pace} onChange={(rate) => set({ rate })} />
          <Slider
            label="Tone" min={-50} max={50} step={5} value={narration.pitch} show={tone} disabled={!narration.voice.startsWith('edge:')}
            hint={narration.voice.startsWith('edge:') ? undefined : "This voice can't change its tone."}
            onChange={(pitch) => set({ pitch })}
          />
          <button className="button" disabled={!chosen} onClick={() => listen(chosen.id, sample(chosen))}>
            {playing ? <Stop size={15} weight="fill" /> : <Play size={15} weight="fill" />} {playing ? 'Stop' : 'Hear how it sounds'}
          </button>
          <Check label="Read chapter titles aloud" checked={narration.speak_titles} onChange={(speak_titles) => set({ speak_titles })} />
        </Fold>
        <Fold title="Give characters their own voices" now={cast.length ? plural(cast.length, 'character') : 'One voice for everyone'}>
          <Cast project={project} cast={cast} sample={sample} onChange={(next) => book.changeSettings('cast', next)} />
        </Fold>
        <Fold title="Fix how a word is said" now={pronunciations.length ? plural(pronunciations.length, 'word') : 'None yet'}>
          <Pronunciations items={pronunciations} onChange={(next) => book.changeSettings('pronunciations', next)} />
        </Fold>
        <Fold title="A different voice for one chapter" now={ownVoices ? plural(ownVoices, 'chapter') : 'Same voice throughout'}>
          <ChapterVoices project={project} reload={book.reload} sample={sample} />
        </Fold>
        <Fold title="Music" now={music ? plural(music, 'file') : 'None'}>
          <p>Use only music you made or are allowed to use.</p>
          <ul className="rows">
            {MUSIC.map(([slot, title, hint]) => (
              <MusicSlot key={slot} project={project} accept={book.accept} slot={slot} title={title} hint={hint} />
            ))}
          </ul>
          {assets.ambience && (
            <Slider label="How loud the background is" min={-50} max={-6} value={audio.ambience_db} show={(n) => (n < -36 ? 'Very quiet' : n < -20 ? 'Quiet' : 'Loud')} onChange={(v) => setAudio({ ambience_db: v })} />
          )}
        </Fold>
        <Fold title="Pauses and loudness" now={audio.loudness === 'online' ? 'Louder, for YouTube' : 'Set for audiobooks'}>
          <Choice
            legend="Where will people listen most?"
            name="loudness"
            value={audio.loudness}
            onChange={(loudness) => setAudio({ loudness })}
            options={[
              { value: 'audiobook', label: 'In an audiobook app or store', hint: 'Meets the usual rules of audiobook stores.' },
              { value: 'online', label: 'On YouTube or as a podcast', hint: 'A little louder, to match other videos.' },
            ]}
          />
          <Slider label="Pause after a chapter title" min={0} max={5} step={0.1} value={audio.title_pause} show={seconds} onChange={(v) => setAudio({ title_pause: v })} />
          <Slider label="Pause between paragraphs" min={0} max={2} step={0.05} value={audio.paragraph_pause} show={seconds} onChange={(v) => setAudio({ paragraph_pause: v })} />
          <Slider label="Pause when the scene changes" min={0} max={6} step={0.1} value={audio.scene_pause} show={seconds} onChange={(v) => setAudio({ scene_pause: v })} />
          <Slider label="Pause between chapters" min={0} max={10} step={0.5} value={audio.chapter_gap} show={seconds} onChange={(v) => setAudio({ chapter_gap: v })} />
        </Fold>
      </div>
    </div>
  )
}
