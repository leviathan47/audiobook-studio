/** The book opened last, with what the library already knew about it, so its page can appear at once. */
export const opened = { id: null, book: null }

export function open(book) {
  opened.id = book.id
  opened.book = book
  // The page is photographed before React draws again, so the book on the shelf gets its name here.
  for (const volume of document.querySelectorAll('.volume[data-book]')) {
    volume.style.viewTransitionName = volume.dataset.book === book.id ? 'open-book' : ''
  }
}
