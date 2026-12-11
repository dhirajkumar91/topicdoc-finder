import { useLocation, useParams } from 'react-router-dom'
import UserSearch from './UserSearch'

/**
 * Route wrapper for "/" and "/research/:sessionId".
 *
 * Each navigation (opening a session from Recents, or going back to a new
 * research) mounts a fresh search page. The one exception: when a search
 * finishes and the page moves its own URL to the new session, it passes its
 * key along in navigation state so the same instance (with its results and
 * in-progress summaries) is kept.
 */
export default function SearchWorkspace() {
  const { sessionId } = useParams()
  const location = useLocation()
  const instanceKey = location.state?.searchInstanceKey ?? location.key

  return <UserSearch key={instanceKey} instanceKey={instanceKey} sessionId={sessionId} />
}
