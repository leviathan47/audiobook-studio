import { dress } from './look'
import { Rings } from './Rings'

/** A wide area in a book's colours, with its rings. The menu above it takes the same text colour. */
export function Room({ as: Tag = 'section', className = '', look, count, done, playing, children, ...rest }) {
  return (
    <Tag className={`room ${className}`} style={dress(look)} {...rest}>
      <style>{`:root { --top-ink: ${look.text}; }`}</style>
      <Rings look={look} count={count} done={done} playing={playing} />
      {children}
    </Tag>
  )
}
