import { opened } from './opened'

/** A book as an object: its cover, the fold along the spine, and the edge of its pages. */
export function Book({ book, className = '', eager, still }) {
  // The book that was opened last keeps its name, so the browser can carry it from the shelf to its page and back. A "still" copy stays out of it.
  const style = { '--ratio': book.look.ratio, viewTransitionName: !still && opened.id === book.id ? 'open-book' : undefined }
  return (
    <span className={`volume ${className}`} style={style} data-book={still ? undefined : book.id}>
      <img src={book.cover} alt="" loading={eager ? 'eager' : 'lazy'} />
    </span>
  )
}
