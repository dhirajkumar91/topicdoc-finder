// Anonymous per-browser id used to keep each browser's Recents separate
// until accounts exist. Once login is added, send the user's auth token
// instead and drop this header.
const CLIENT_ID_KEY = 'topicdoc-client-id'

let cachedClientId = null

function createId() {
  if (window.crypto?.randomUUID) return window.crypto.randomUUID()
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}-${Math.random().toString(36).slice(2, 12)}`
}

export function getClientId() {
  if (cachedClientId) return cachedClientId
  try {
    const stored = window.localStorage.getItem(CLIENT_ID_KEY)
    if (stored && /^[A-Za-z0-9-]{8,64}$/.test(stored)) {
      cachedClientId = stored
      return stored
    }
    cachedClientId = createId()
    window.localStorage.setItem(CLIENT_ID_KEY, cachedClientId)
  } catch {
    // Storage unavailable: the id lasts for this page load only.
    cachedClientId = cachedClientId || createId()
  }
  return cachedClientId
}

export function clientHeaders(extra = {}) {
  return { 'X-Client-Id': getClientId(), ...extra }
}
