import { createContext, useContext } from 'react'

export const ACCEPT = '.pdf,.epub,.docx,.txt,.html,.htm'
export const ImportContext = createContext({ importing: '', importBook: () => {} })
export const useImport = () => useContext(ImportContext)
