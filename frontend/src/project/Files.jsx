import { Download } from 'lucide-react'
import { bytes, when } from '../format'
import { fileUrl } from './exports'

export function Files({ project, group, data }) {
  if (!data?.files.length) return null
  return (
    <section>
      <div className="section-head">
        <h2>Finished files</h2>
        <a className="button" href={`/api/projects/${project.id}/exports/${group}/zip`} download>
          <Download size={16} /> Download all
        </a>
      </div>
      <p className="hint">Made {when(data.created * 1000)}. Exporting again replaces these.</p>
      <ul className="files">
        {data.files.map((file) => (
          <li key={file.name}>
            <a href={fileUrl(project, group, file.name)} download>
              {file.name}
            </a>
            <span className="hint">{bytes(file.bytes)}</span>
          </li>
        ))}
      </ul>
    </section>
  )
}
