import { createContext, useContext } from 'react'

export const ToastContext = createContext(() => {})

/** Returns notify(message, { action, onAction, error }) */
export const useToast = () => useContext(ToastContext)
