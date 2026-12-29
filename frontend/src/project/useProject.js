import { useCallback, useEffect, useRef, useState } from 'react'
import { api } from '../api'
import { isActive, useJobs } from '../ui/player'
import { useToast } from '../ui/toast'

/** Loads a book, saves changes shortly after they are made, and follows its jobs. */
export function useProject(id) {
  const [project, setProject] = useState(null)
  const [missing, setMissing] = useState(false)
  const [saving, setSaving] = useState('')
  const { jobs } = useJobs()
  const notify = useToast()
  const pending = useRef(null)
  const inFlight = useRef(false)
  const timer = useRef(null)
  const flushRef = useRef(() => {}) // always the latest flush, for timers

  // Server data must not overwrite edits that haven't been saved yet.
  const accept = useCallback((next) => {
    setProject((now) => (now && (pending.current || inFlight.current)
      ? { ...next, title: now.title, author: now.author, settings: { ...now.settings, assets: next.settings.assets } }
      : next))
  }, [])

  const reload = useCallback(async () => {
    try {
      accept(await api.get(`/projects/${id}`))
    } catch (error) {
      if (error.status === 404) setMissing(true)
    }
  }, [id, accept])

  const flush = useCallback(async () => {
    clearTimeout(timer.current)
    if (inFlight.current || !pending.current) return
    const body = pending.current
    pending.current = null
    inFlight.current = true
    let result = null
    try {
      result = await api.patch(`/projects/${id}`, body)
      setSaving('Saved')
    } catch (error) {
      setSaving('')
      if (!error.status) {
        pending.current = { ...body, ...pending.current }
        timer.current = setTimeout(() => flushRef.current(), 3000)
      }
      notify(error.message, { error: true })
    }
    inFlight.current = false
    if (result) accept(result)
    if (result && pending.current) flushRef.current()
  }, [id, accept, notify])
  useEffect(() => {
    flushRef.current = flush
  }, [flush])

  const change = useCallback((fields) => {
    setProject((now) => ({ ...now, ...fields }))
    pending.current = { ...pending.current, ...fields }
    setSaving('Saving')
    clearTimeout(timer.current)
    timer.current = setTimeout(() => flushRef.current(), 500)
  }, [])

  /** changeSettings('audio', { chapter_gap: 3 }) or changeSettings('rights', 'own') */
  const changeSettings = (section, value) => {
    const old = project.settings[section]
    const merged = value && typeof value === 'object' && !Array.isArray(value) ? { ...old, ...value } : value
    change({ settings: { ...project.settings, [section]: merged } })
  }

  const mine = jobs.filter((job) => job.project_id === id)
  const active = mine.filter(isActive)
  // The message changes with every chapter, and the count changes when a job ends.
  const activity = `${active.map((job) => job.message).join()}|${mine.length - active.length}`
  useEffect(() => {
    const wait = setTimeout(reload, 0)
    return () => clearTimeout(wait)
  }, [reload, activity])

  useEffect(() => () => flushRef.current(), [])

  return { project, missing, saving, jobs: mine, active, accept, reload, change, changeSettings, flush }
}
