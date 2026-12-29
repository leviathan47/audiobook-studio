import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { api } from '../api'
import { JobsContext, isActive } from './player'

/** Keeps the job list current: often while something runs, rarely otherwise. */
export function JobsProvider({ children }) {
  const [jobs, setJobs] = useState([])
  const [online, setOnline] = useState(true)
  const timer = useRef(null)
  const alive = useRef(true)
  const refreshRef = useRef(() => {})

  const refresh = useCallback(async () => {
    clearTimeout(timer.current)
    let delay = 5000
    try {
      const next = await api.get('/jobs')
      setJobs(next)
      setOnline(true)
      if (next.some(isActive)) delay = 1000
    } catch (error) {
      if (!error.status) setOnline(false)
      delay = 2500
    }
    clearTimeout(timer.current)
    if (alive.current) timer.current = setTimeout(() => refreshRef.current(), delay)
  }, [])

  useEffect(() => {
    alive.current = true
    refreshRef.current = refresh
    timer.current = setTimeout(refresh, 0)
    return () => {
      alive.current = false
      clearTimeout(timer.current)
    }
  }, [refresh])

  const value = useMemo(() => ({ jobs, online, refresh }), [jobs, online, refresh])
  return <JobsContext.Provider value={value}>{children}</JobsContext.Provider>
}
