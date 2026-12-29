import { useMemo, useState } from 'react'
import { api } from '../api'
import { ImportContext } from './importing'
import { open } from './opened'
import { useToast } from './toast'

const carriesFiles = (event) => event.dataTransfer.types.includes('Files')

/** Lets a book be added from every page, with a button or by dropping the file anywhere. */
export function ImportProvider({ children }) {
  const [importing, setImporting] = useState('')
  const [dragging, setDragging] = useState(false)
  const notify = useToast()
  const value = useMemo(
    () => ({
      importing,
      importBook: async (file) => {
        setImporting(file.name)
        try {
          const book = await api.upload('POST', '/projects', file)
          open(book)
          window.location.hash = `#/book/${book.id}`
        } catch (error) {
          notify(error.message, { error: true })
        }
        setImporting('')
      },
    }),
    [importing, notify],
  )
  return (
    <ImportContext.Provider value={value}>
      <div
        onDragOver={(e) => {
          if (!carriesFiles(e)) return
          e.preventDefault()
          setDragging(true)
        }}
        onDragLeave={(e) => !e.currentTarget.contains(e.relatedTarget) && setDragging(false)}
        onDrop={(e) => {
          if (!carriesFiles(e)) return
          e.preventDefault()
          setDragging(false)
          if (e.dataTransfer.files[0] && !importing) value.importBook(e.dataTransfer.files[0])
        }}
      >
        {dragging && <div className="drop-over">Let go to add this book</div>}
        {children}
      </div>
    </ImportContext.Provider>
  )
}
