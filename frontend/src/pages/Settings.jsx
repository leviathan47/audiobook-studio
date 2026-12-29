import { useEffect, useState } from 'react'
import { CircleAlert, CircleCheck, CirclePlus } from 'lucide-react'
import { api } from '../api'
import { bytes } from '../format'
import { useToast } from '../ui/toast'

function Status({ ready, extra, title, children }) {
  return (
    <li className="status">
      {ready ? <CircleCheck className="good" size={20} /> : extra ? <CirclePlus size={20} /> : <CircleAlert className="bad" size={20} />}
      <div>
        <strong>{title}</strong>
        <p>{children}</p>
      </div>
    </li>
  )
}

export default function Settings() {
  const [system, setSystem] = useState(null)
  const notify = useToast()
  useEffect(() => {
    api.get('/system').then(setSystem).catch((error) => notify(error.message, { error: true }))
  }, [notify])
  return (
    <div className="wrap page page-plain">
      <header className="page-head">
        <h1>Settings</h1>
      </header>
      {system && (
        <>
          <h2>Is everything working?</h2>
          <ul className="statuses">
            <Status ready={system.ffmpeg.ready} title="FFmpeg, for audio and video">
              {system.ffmpeg.reason || 'Found and working.'}
            </Status>
            {system.engines.map((engine) => (
              <Status key={engine.id} ready={engine.ready} extra={system.engines.some((other) => other.ready)} title={engine.ready ? engine.label : `${engine.label} (optional)`}>
                {engine.reason || engine.description}
              </Status>
            ))}
            <Status ready={system.free_bytes > 6e9} title="Free disk space">
              {bytes(system.free_bytes)} free. A ten-hour book needs about 6 GB while it is being made.
            </Status>
          </ul>
          <h2>Where your books are kept</h2>
          <p>
            <code>{system.data_dir}</code>
          </p>
          <p className="hint">Everything stays in this folder on your computer. Copy it to make a backup.</p>
          <p className="hint">Version {system.version}</p>
        </>
      )}
    </div>
  )
}
