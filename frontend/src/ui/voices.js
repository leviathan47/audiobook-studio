import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { useToast } from './toast'

let request = null
/** The voice list is large and rarely changes, so all components share one download. */
export function loadVoices(again = false) {
  if (!request || again) {
    request = api.get('/voices').catch((error) => {
      request = null
      throw error
    })
  }
  return request
}

export function useVoices() {
  const [voices, setVoices] = useState([])
  const notify = useToast()
  useEffect(() => {
    let current = true
    loadVoices()
      .then((list) => current && setVoices(list))
      .catch((error) => current && notify(error.message, { error: true }))
    return () => {
      current = false
    }
  }, [notify])
  return voices
}

export function voiceName(voices, id) {
  const voice = voices.find((v) => v.id === id)
  if (voice) return `${voice.name}, ${voice.language} (${voice.locale.split('-').pop().toUpperCase()})`
  return id.split(':').pop()
}

/** "Oliver", from an id such as "edge:en-GB-OliverNeural" or "kokoro:bf_emma" */
export function firstName(id) {
  const name = id.split(/[:_-]/).pop().replace(/(Multilingual|Expressive)?Neural$/, '')
  return name.charAt(0).toUpperCase() + name.slice(1)
}

const ACCENTS = {
  US: 'American', GB: 'British', IN: 'Indian', AU: 'Australian', CA: 'Canadian', IE: 'Irish', NZ: 'New Zealand', ZA: 'South African',
  MX: 'Mexican', ES: 'Spanish', AR: 'Argentine', BR: 'Brazilian', PT: 'European', FR: 'French', BE: 'Belgian', CH: 'Swiss',
}

/** "American, female" */
export function describe(voice) {
  const region = voice.locale.split('-').pop().toUpperCase()
  let place = ''
  try {
    place = new Intl.DisplayNames(['en'], { type: 'region' }).of(region)
  } catch {
    // Not a country code. The language alone will do.
  }
  const accent = ACCENTS[region] && !(region === 'IN' && !voice.locale.startsWith('en')) ? ACCENTS[region] : place ? `${voice.language}, ${place}` : voice.language
  return [accent, voice.gender.toLowerCase()].filter(Boolean).join(', ')
}

const STARTERS = ['Ava', 'Andrew', 'Hollie', 'Oliver', 'Emma', 'Brian']

/** Microsoft's multilingual voices answered about five times slower than its others when this was measured. */
export const isSlow = (voice) => voice.id.startsWith('edge:') && voice.id.includes('Multilingual')

/** Six voices to begin with, in the language of the book, with the chosen one always among them. */
export function starters(voices, language, chosenId) {
  const code = (language || 'en').slice(0, 2).toLowerCase()
  const fitting = voices.filter((v) => v.locale.toLowerCase().startsWith(code) && !v.name.includes('('))
  const women = fitting.filter((v) => v.gender === 'Female')
  const men = fitting.filter((v) => v.gender !== 'Female')
  const mixed = fitting.flatMap((_, i) => [women[i], men[i]]).filter(Boolean)
  const known = code === 'en' ? STARTERS.map((name) => fitting.find((v) => v.name === name && v.provider === 'edge')).filter(Boolean) : []
  const list = [...new Set([...known, ...mixed])].slice(0, 6)
  const chosen = voices.find((v) => v.id === chosenId)
  return !chosen || list.includes(chosen) ? list : [chosen, ...list.slice(0, 5)]
}

/** Returns [idBeingPlayed, listen(voice, options)] */
export function usePreview() {
  const audio = useRef(null)
  const [busy, setBusy] = useState(null)
  const notify = useToast()

  const stop = useCallback(() => {
    if (audio.current) {
      audio.current.pause()
      URL.revokeObjectURL(audio.current.src)
      audio.current = null
    }
    setBusy(null)
  }, [])

  const listen = useCallback(
    async (voice, options = {}) => {
      stop()
      if (busy?.voice === voice) return
      const token = { voice }
      setBusy(token)
      try {
        const blob = await api.post('/voices/preview', { voice, ...options })
        const element = new Audio(URL.createObjectURL(blob))
        audio.current = element
        element.onended = stop
        await element.play()
      } catch (error) {
        stop()
        if (error.name !== 'AbortError') notify(error.message, { error: true })
      }
    },
    [busy, notify, stop],
  )

  useEffect(() => () => audio.current?.pause(), [])
  return [busy?.voice ?? null, listen]
}
