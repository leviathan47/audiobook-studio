import { useEffect, useState } from 'react'
import { api } from '../api'
import { plural } from '../format'
import { Check, Text } from '../ui/controls'
import { fileUrl, useExports } from './exports'
import { Files } from './Files'
import { Rights } from './Rights'

export default function PublishTab({ book, project, start, busy }) {
  const [video, setVideo] = useState(true)
  const [preview, setPreview] = useState(null)
  const exports = useExports(project, 'publish', book.jobs)
  const own = project.settings.publish
  const set = (key) => (value) => book.changeSettings('publish', { [key]: value })
  const waiting = project.chapters.filter((c) => c.included && c.state !== 'ready').length
  const reason = waiting
    ? `${plural(waiting, 'chapter')} still ${waiting === 1 ? 'needs' : 'need'} narrating.`
    : project.settings.rights
      ? ''
      : 'Choose what right you have to this book.'

  useEffect(() => {
    let current = true
    api.get(`/projects/${project.id}/publishing`).then((data) => current && setPreview(data)).catch(() => {})
    return () => {
      current = false
    }
  }, [project.id, project.updated_at, project.ready])

  const has = (name) => exports?.files.some((f) => f.name === name)
  return (
    <div className="page page-narrow sections">
      <section>
        <h2>For YouTube</h2>
        <p className="lead">
          Sonora makes a video with a title card for each chapter, a thumbnail, subtitles, and text to paste. It never uploads anything. You do
          that yourself.
        </p>
        <Text label="Video title" value={own.title} placeholder={preview?.title} maxLength={300} onChange={set('title')} />
        <Text label="Description" multiline value={own.description} placeholder="A few sentences about the book. Chapter times and credits are added for you." maxLength={8000} onChange={set('description')} />
        <Text label="Tags, separated by commas" value={own.tags} placeholder={preview?.tags} maxLength={1000} onChange={set('tags')} />
        <Check label="Say in the description that the voice is computer-generated" checked={own.mention_ai} onChange={set('mention_ai')} />
      </section>
      {preview && (
        <section>
          <h2>How it will read</h2>
          <div className="preview">
            <strong>{preview.title}</strong>
            <pre>{preview.description}</pre>
          </div>
          {preview.notes.map((note) => (
            <p key={note} className="note">{note}</p>
          ))}
        </section>
      )}
      <Rights book={book} project={project} />
      <section>
        <Check label="Make the video" hint="Untick to make only the pictures, subtitles and text, which is much faster." checked={video} onChange={setVideo} />
        <div className="button-row">
          <button className="button button-main" disabled={busy || Boolean(reason)} onClick={() => start('publish', { video })}>
            Make the publishing kit
          </button>
          {reason && <span className="hint">{reason}</span>}
        </div>
      </section>
      {has('video.mp4') && (
        <video controls preload="metadata" poster={`${fileUrl(project, 'publish', 'thumbnail.jpg')}?inline=true&v=${exports.created}`} src={`${fileUrl(project, 'publish', 'video.mp4')}?inline=true&v=${exports.created}`} />
      )}
      <Files project={project} group="publish" data={exports} />
    </div>
  )
}
