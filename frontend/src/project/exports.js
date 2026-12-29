import { useEffect, useState } from 'react'
import { api } from '../api'

const encode = (name) => name.split('/').map(encodeURIComponent).join('/')
export const fileUrl = (project, group, name) => `/api/projects/${project.id}/exports/${group}/file/${encode(name)}`

export function useExports(project, group, jobs) {
  const [data, setData] = useState(null)
  const finished = jobs.filter((job) => job.status === 'done').length
  useEffect(() => {
    let current = true
    api.get(`/projects/${project.id}/exports`).then((all) => current && setData(all[group])).catch(() => {})
    return () => {
      current = false
    }
  }, [project.id, group, finished])
  return data
}
