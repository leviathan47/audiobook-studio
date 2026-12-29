import { useMemo, useState } from 'react'
import { Play, Search, Stop } from './icons'
import { plural } from '../format'
import { Dialog } from './controls'
import { describe, isSlow, usePreview, useVoices, voiceName } from './voices'

export function VoiceBrowser({ value, onPick, sample }) {
  const voices = useVoices()
  const [playing, listen] = usePreview()
  const chosen = voices.find((v) => v.id === value)
  const [query, setQuery] = useState('')
  const [language, setLanguage] = useState(null)
  const [gender, setGender] = useState('')
  const languages = useMemo(() => [...new Set(voices.map((v) => v.language))].sort(), [voices])
  const picked = language ?? chosen?.language ?? (languages.includes('English') ? 'English' : '')
  const found = voices.filter(
    (v) =>
      (!picked || v.language === picked) &&
      (!gender || v.gender === gender) &&
      `${v.name} ${v.locale} ${v.language}`.toLowerCase().includes(query.trim().toLowerCase()),
  )

  return (
    <div className="voice-browser">
      <div className="voice-filters">
        <label className="search">
          <Search size={16} />
          <input type="search" placeholder="Search by name" aria-label="Search voices" value={query} onChange={(e) => setQuery(e.target.value)} />
        </label>
        <select className="input" aria-label="Language" value={picked} onChange={(e) => setLanguage(e.target.value)}>
          <option value="">All languages</option>
          {languages.map((name) => (
            <option key={name}>{name}</option>
          ))}
        </select>
        <select className="input" aria-label="Gender" value={gender} onChange={(e) => setGender(e.target.value)}>
          <option value="">Any gender</option>
          <option>Female</option>
          <option>Male</option>
        </select>
      </div>
      <p className="hint">{plural(found.length, 'voice')}</p>
      <ul className="voice-list">
        {found.map((voice) => (
          <li key={voice.id} className={voice.id === value ? 'chosen' : ''}>
            <button className="icon-button" aria-label={playing === voice.id ? `Stop ${voice.name}` : `Listen to ${voice.name}`} onClick={() => listen(voice.id, sample?.(voice))}>
              {playing === voice.id ? <Stop size={16} weight="fill" /> : <Play size={16} weight="fill" />}
            </button>
            <span>
              <strong>{voice.name}</strong>
              <small>
                {describe(voice)}
                {voice.provider !== 'edge' && ', on this computer'}
                {isSlow(voice) && ', slow for long books'}
              </small>
            </span>
            {onPick && (
              <button className="button" disabled={voice.id === value} onClick={() => onPick(voice.id)}>
                {voice.id === value ? 'In use' : 'Use'}
              </button>
            )}
          </li>
        ))}
      </ul>
      {!found.length && voices.length > 0 && <p className="hint">No voice matches. Try another language or clear the search.</p>}
    </div>
  )
}

export function VoiceButton({ value, onChange, label, placeholder, sample }) {
  const voices = useVoices()
  const [open, setOpen] = useState(false)
  return (
    <>
      <button className="voice-button" aria-label={`${label}: ${value ? voiceName(voices, value) : placeholder}. Change`} onClick={() => setOpen(true)}>
        <span>{value ? voiceName(voices, value) : placeholder}</span>
        <em>Change</em>
      </button>
      {open && (
        <Dialog title={label} onClose={() => setOpen(false)} wide>
          <VoiceBrowser
            value={value}
            sample={sample}
            onPick={(id) => {
              onChange(id)
              setOpen(false)
            }}
          />
        </Dialog>
      )}
    </>
  )
}
