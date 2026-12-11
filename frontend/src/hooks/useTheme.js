import { useEffect, useState } from 'react'
import { getInitialTheme, getSavedTheme, saveTheme, watchSystemTheme } from '../services/theme'

// The app-wide light/dark mode. Every layout uses this hook, so all pages
// share one saved preference. The .dark class goes on <body>, not <html>:
// see the dark mode notes in index.css.
export default function useTheme() {
  const [theme, setTheme] = useState(getInitialTheme)

  useEffect(() => {
    document.body.classList.toggle('dark', theme === 'dark')
  }, [theme])

  // Follow the operating system until the user picks a mode themselves.
  useEffect(() => watchSystemTheme((systemTheme) => {
    if (!getSavedTheme()) setTheme(systemTheme)
  }), [])

  const toggleTheme = () => {
    const next = theme === 'dark' ? 'light' : 'dark'
    saveTheme(next)
    setTheme(next)
  }

  return { theme, toggleTheme }
}
