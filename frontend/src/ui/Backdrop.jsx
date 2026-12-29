/** The book's painting, or its own cover, filling the space behind. */
export function Backdrop({ book, soft = !book.look.painting }) {
  const [x, y] = book.look.focus
  return (
    <div className={`backdrop ${soft ? 'backdrop-soft' : ''}`} aria-hidden="true">
      <img src={book.art} alt="" style={{ objectPosition: `${x * 100}% ${y * 100}%` }} />
    </div>
  )
}
