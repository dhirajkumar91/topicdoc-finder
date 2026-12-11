import API_BASE_URL from './api'
import { clientHeaders } from './clientId'

async function request(path, options = {}) {
  const response = await fetch(`${API_BASE_URL}/api/activity${path}`, {
    ...options,
    headers: clientHeaders(options.body ? { 'Content-Type': 'application/json' } : {}),
  })

  if (!response.ok) {
    const error = new Error(
      response.status === 404 ? 'This research session no longer exists.' : `Request failed: ${response.status}`,
    )
    error.status = response.status
    throw error
  }

  return response.status === 204 ? null : response.json()
}

export function listActivity({ limit = 30, offset = 0 } = {}) {
  return request(`/?limit=${limit}&offset=${offset}`)
}

export function getActivity(sessionId) {
  return request(`/${encodeURIComponent(sessionId)}`)
}

export function updateActivity(sessionId, changes) {
  return request(`/${encodeURIComponent(sessionId)}`, {
    method: 'PATCH',
    body: JSON.stringify(changes),
  })
}

export function deleteActivity(sessionId) {
  return request(`/${encodeURIComponent(sessionId)}`, { method: 'DELETE' })
}
