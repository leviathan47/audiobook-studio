import { useCallback, useState } from 'react'
import { Close } from './icons'
import { ToastContext } from './toast'

let next = 1

export function ToastProvider({ children }) {
  const [toasts, setToasts] = useState([])
  const close = useCallback((id) => setToasts((all) => all.filter((t) => t.id !== id)), [])
  const notify = useCallback(
    (message, options = {}) => {
      const id = next++
      setToasts((all) => [...all.filter((t) => t.message !== message), { id, message, ...options }].slice(-3))
      setTimeout(() => close(id), options.error ? 9000 : 6000)
    },
    [close],
  )
  return (
    <ToastContext.Provider value={notify}>
      {children}
      <div className="toasts" role="status" aria-live="polite">
        {toasts.map((toast) => (
          <div key={toast.id} className={`toast ${toast.error ? 'toast-error' : ''}`}>
            <span>{toast.message}</span>
            {toast.action && (
              <button
                className="toast-action"
                onClick={() => {
                  toast.onAction()
                  close(toast.id)
                }}
              >
                {toast.action}
              </button>
            )}
            <button className="icon-button" aria-label="Close message" onClick={() => close(toast.id)}>
              <Close size={16} />
            </button>
          </div>
        ))}
      </div>
    </ToastContext.Provider>
  )
}
