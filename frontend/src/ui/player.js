import { createContext, useContext } from 'react'

export const PlayerContext = createContext(null)
export const usePlayer = () => useContext(PlayerContext)

export const JobsContext = createContext({ jobs: [], online: true, refresh: () => {} })
export const useJobs = () => useContext(JobsContext)
export const isActive = (job) => job.status === 'queued' || job.status === 'running'

const savedKey = (id) => `sonora-position-${id}`

export function readPosition(projectId) {
  try {
    return JSON.parse(localStorage.getItem(savedKey(projectId)))
  } catch {
    return null
  }
}

export function savePosition(projectId, position) {
  try {
    localStorage.setItem(savedKey(projectId), JSON.stringify(position))
  } catch {
    // Private windows can refuse storage. Playback still works.
  }
}
