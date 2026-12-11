import { useEffect, useState, useSyncExternalStore } from 'react'

// The sidebar has exactly two states, like Claude and Gemini:
//  - a rail (icons only, RAIL_WIDTH wide), or
//  - expanded, between MIN_EXPANDED_WIDTH and MAX_WIDTH.
// Dragging below SNAP_TO_RAIL_AT snaps to the rail; anything wider snaps to
// at least the minimum expanded width, so there is no half-collapsed state.
export const RAIL_WIDTH = 64
export const MIN_EXPANDED_WIDTH = 232
export const MAX_WIDTH = 420
export const DEFAULT_WIDTH = 256
const SNAP_TO_RAIL_AT = 150
const KEYBOARD_STEP = 16

function normalizeWidth(value) {
  if (!Number.isFinite(value)) return null
  if (value < SNAP_TO_RAIL_AT) return RAIL_WIDTH
  return Math.min(MAX_WIDTH, Math.max(MIN_EXPANDED_WIDTH, Math.round(value)))
}

function readWidth(key) {
  try {
    const stored = window.localStorage.getItem(key)
    return stored === null ? null : normalizeWidth(Number(stored))
  } catch {
    return null
  }
}

function writeWidth(key, value) {
  try {
    window.localStorage.setItem(key, String(value))
  } catch {
    // The layout stays usable when browser storage is unavailable.
  }
}

// Desktop (md and up) shows the sidebar in the page; below that it is a
// drawer, which is always shown expanded.
const DESKTOP_QUERY = '(min-width: 768px)'
function subscribeDesktop(onChange) {
  const query = window.matchMedia(DESKTOP_QUERY)
  query.addEventListener('change', onChange)
  return () => query.removeEventListener('change', onChange)
}
export function useIsDesktop() {
  return useSyncExternalStore(subscribeDesktop, () => window.matchMedia(DESKTOP_QUERY).matches)
}

export default function useResizableSidebar(widthKey, lastExpandedKey) {
  const [width, setWidth] = useState(() => readWidth(widthKey) ?? DEFAULT_WIDTH)
  const [lastExpanded, setLastExpanded] = useState(() => {
    const stored = readWidth(lastExpandedKey)
    return stored && stored !== RAIL_WIDTH ? stored : DEFAULT_WIDTH
  })
  const [isResizing, setIsResizing] = useState(false)
  const isRail = width === RAIL_WIDTH

  useEffect(() => {
    writeWidth(widthKey, width)
    writeWidth(lastExpandedKey, lastExpanded)
  }, [widthKey, lastExpandedKey, width, lastExpanded])

  // Finish a drag even when the pointer is released outside the handle.
  useEffect(() => {
    if (!isResizing) return undefined
    const stop = () => setIsResizing(false)
    window.addEventListener('pointerup', stop)
    window.addEventListener('pointercancel', stop)
    return () => {
      window.removeEventListener('pointerup', stop)
      window.removeEventListener('pointercancel', stop)
    }
  }, [isResizing])

  const applyWidth = (raw) => {
    const next = normalizeWidth(raw)
    if (next === null) return
    setWidth(next)
    if (next !== RAIL_WIDTH) setLastExpanded(next)
  }

  const toggle = () => setWidth(isRail ? lastExpanded : RAIL_WIDTH)
  const expand = () => {
    if (isRail) setWidth(lastExpanded)
  }

  const resizeHandleProps = {
    role: 'separator',
    'aria-label': 'Resize sidebar',
    'aria-orientation': 'vertical',
    'aria-valuemin': RAIL_WIDTH,
    'aria-valuemax': MAX_WIDTH,
    'aria-valuenow': width,
    tabIndex: 0,
    title: 'Drag to resize or collapse · Double-click to reset',
    onPointerDown(event) {
      if (event.button !== 0) return
      event.preventDefault()
      event.currentTarget.setPointerCapture?.(event.pointerId)
      setIsResizing(true)
    },
    onPointerMove(event) {
      if (isResizing) applyWidth(event.clientX)
    },
    onPointerUp: () => setIsResizing(false),
    onPointerCancel: () => setIsResizing(false),
    onDoubleClick: () => applyWidth(DEFAULT_WIDTH),
    onKeyDown(event) {
      if (event.key === 'ArrowLeft') {
        event.preventDefault()
        if (isRail) return
        const next = width - KEYBOARD_STEP
        if (next < MIN_EXPANDED_WIDTH) setWidth(RAIL_WIDTH)
        else applyWidth(next)
      }
      if (event.key === 'ArrowRight') {
        event.preventDefault()
        applyWidth(isRail ? lastExpanded : width + KEYBOARD_STEP)
      }
    },
  }

  return { width, isRail, isResizing, toggle, expand, resizeHandleProps }
}
