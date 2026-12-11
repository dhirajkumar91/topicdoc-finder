import { BrowserRouter, Navigate, Routes, Route } from 'react-router-dom'

import SearchWorkspace from './pages/SearchWorkspace'
import ResearchDiscovery from './pages/ResearchDiscovery'
import Documents from './pages/Documents'
import AdminLayout from './layouts/AdminLayout'
import UserLayout from './layouts/UserLayout'
import PaperAnalysis from './pages/PaperAnalysis'
import PaperGapAnalyzer from './pages/PaperGapAnalyzer'
import CrossPaperAnalysis from './pages/CrossPaperAnalysis'
import ProjectWorkspace from './pages/ProjectWorkspace'

function App() {
  return (
    <BrowserRouter>
      <Routes>
        {/* User workspace */}
        <Route element={<UserLayout />}>
          <Route path="/" element={<SearchWorkspace />} />
          {/* A saved search opened from Recents */}
          <Route path="/research/:sessionId" element={<SearchWorkspace />} />
          <Route path="/paper-analysis" element={<PaperAnalysis />} />
          <Route path="/paper-gap-analyzer" element={<PaperGapAnalyzer />} />
          <Route path="/cross-paper-analysis" element={<CrossPaperAnalysis />} />
          <Route path="/projects/:projectId" element={<ProjectWorkspace />} />
        </Route>

        {/* Admin workspace */}
        <Route path="/admin" element={<AdminLayout />}>
          {/* No separate dashboard: Documents is the admin home */}
          <Route index element={<Navigate to="documents" replace />} />
          <Route path="discovery" element={<ResearchDiscovery />} />
          <Route path="documents" element={<Documents />} />
        </Route>
      </Routes>
    </BrowserRouter>
  )
}

export default App
