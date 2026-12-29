import { useEffect, useState } from 'react'
import { api } from '../api'
import { useToast } from './toast'

/** The spoken sentences of a chapter, as [start, end, text]. */
export function useMarks(projectId, chapter) {
  const [found, setFound] = useState({ url: null, marks: [] })
  const notify = useToast()
  const url = chapter.audio?.url
  useEffect(() => {
    let current = true
    api
      .get(`/projects/${projectId}/chapters/${chapter.id}/marks`)
      .then((marks) => current && setFound({ url, marks }))
      .catch((error) => current && notify(error.message, { error: true }))
    return () => {
      current = false
    }
  }, [projectId, chapter.id, url, notify])
  return found.url === url ? found.marks : []
}
