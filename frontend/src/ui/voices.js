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
