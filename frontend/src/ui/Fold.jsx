import { ChevronDown } from 'lucide-react'

/** An optional setting that stays out of the way and says in a few words how it is set. */
export function Fold({ title, now, children }) {
  return (
    <details className="fold">
      <summary>
        <strong>{title}</strong>
        <span>{now}</span>
        <ChevronDown size={20} />
      </summary>
      <div className="fold-body">{children}</div>
    </details>
  )
}
