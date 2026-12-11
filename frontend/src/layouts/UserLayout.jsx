import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom'
import {
  Search,
  BookOpen,
  Menu,
  X,
  PanelLeftClose,
  PanelLeftOpen,
  WandSparkles,
  FileSearch,
  GitCompareArrows,
  Folder,
  ChevronDown,
  ChevronRight,
  Plus,
  MoreHorizontal,
  Pencil,
  Trash2,
  X as CloseIcon,
} from 'lucide-react'

const SIDEBAR_WIDTH_KEY = 'topicdoc-user-sidebar-width'
const LAST_EXPANDED_WIDTH_KEY = 'topicdoc-user-sidebar-last-expanded-width'
const MIN_SIDEBAR_WIDTH = 64
const MAX_SIDEBAR_WIDTH = 420
const DEFAULT_SIDEBAR_WIDTH = 256
const COMPACT_BREAKPOINT = 210
const BRAND_BREAKPOINT = 245
const PROJECTS_KEY = 'topicdoc-workspace-projects'

function readProjects() {
  try {
    const value = JSON.parse(window.localStorage.getItem(PROJECTS_KEY) || '[]')
    return Array.isArray(value) ? value.filter((project) => project?.id && project?.name) : []
  } catch {
    return []
  }
}

function createProjectId() {
  return window.crypto?.randomUUID?.() || `project-${Date.now()}-${Math.random().toString(36).slice(2)}`
}

function readWidth(key, fallback, min = MIN_SIDEBAR_WIDTH) {
  try {
    const value = Number(window.localStorage.getItem(key))
    return Number.isFinite(value) && value >= min
      ? Math.min(MAX_SIDEBAR_WIDTH, value)
      : fallback
  } catch {
    return fallback
  }
}

export default function UserLayout() {
  const [sidebarWidth, setSidebarWidth] = useState(() =>
    readWidth(SIDEBAR_WIDTH_KEY, DEFAULT_SIDEBAR_WIDTH),
  )
  const [lastExpandedWidth, setLastExpandedWidth] = useState(() =>
    readWidth(LAST_EXPANDED_WIDTH_KEY, DEFAULT_SIDEBAR_WIDTH, COMPACT_BREAKPOINT),
  )
  const [isResizing, setIsResizing] = useState(false)
  const [isMobileOpen, setIsMobileOpen] = useState(false)
  const [projects, setProjects] = useState(readProjects)
  const [projectsOpen, setProjectsOpen] = useState(true)
  const [projectDialog, setProjectDialog] = useState(undefined)
  const [projectName, setProjectName] = useState('')
  const [projectDescription, setProjectDescription] = useState('')
  const [projectMenu, setProjectMenu] = useState(null)
  const location = useLocation()
  const navigate = useNavigate()

  const isCollapsed = sidebarWidth <= 80
  const isCompact = sidebarWidth < COMPACT_BREAKPOINT
  const showBrand = sidebarWidth >= BRAND_BREAKPOINT
  const isProjectPage = location.pathname.startsWith('/projects/')

  useEffect(() => {
    try {
      window.localStorage.setItem(SIDEBAR_WIDTH_KEY, String(sidebarWidth))
      if (sidebarWidth >= COMPACT_BREAKPOINT) {
        window.localStorage.setItem(LAST_EXPANDED_WIDTH_KEY, String(sidebarWidth))
      }
    } catch {
      // The layout remains usable when browser storage is unavailable.
    }
  }, [sidebarWidth])

  useEffect(() => {
    try {
      window.localStorage.setItem(PROJECTS_KEY, JSON.stringify(projects))
    } catch {
      // Project navigation remains available for the current session.
    }
  }, [projects])

  useEffect(() => {
    setIsMobileOpen(false)
  }, [location.pathname])

  useEffect(() => {
    if (!isMobileOpen) return undefined
    function handleKeyDown(event) {
      if (event.key === 'Escape') setIsMobileOpen(false)
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [isMobileOpen])

  useEffect(() => {
    if (!isResizing) return undefined
    function stopResize() {
      setIsResizing(false)
    }
    window.addEventListener('pointerup', stopResize)
    window.addEventListener('pointercancel', stopResize)
    return () => {
      window.removeEventListener('pointerup', stopResize)
      window.removeEventListener('pointercancel', stopResize)
    }
  }, [isResizing])

  function toggleSidebar() {
    if (isCollapsed) {
      setSidebarWidth(Math.max(COMPACT_BREAKPOINT, lastExpandedWidth))
    } else {
      setLastExpandedWidth(sidebarWidth)
      setSidebarWidth(MIN_SIDEBAR_WIDTH)
    }
  }

  function handleResizePointerDown(event) {
    if (event.button !== 0) return
    event.preventDefault()
    event.currentTarget.setPointerCapture?.(event.pointerId)
    setIsResizing(true)
  }

  function handleResizePointerMove(event) {
    if (!isResizing) return
    const nextWidth = Math.min(
      MAX_SIDEBAR_WIDTH,
      Math.max(MIN_SIDEBAR_WIDTH, event.clientX),
    )
    setSidebarWidth(nextWidth)
    if (nextWidth >= COMPACT_BREAKPOINT) setLastExpandedWidth(nextWidth)
  }

  function openProjectDialog(project = null) {
    setProjectMenu(null)
    setProjectName(project?.name || '')
    setProjectDescription(project?.description || '')
    setProjectDialog(project)
  }

  function saveProject(event) {
    event.preventDefault()
    const name = projectName.trim()
    if (!name) return
    if (projectDialog) {
      setProjects((items) => items.map((item) => item.id === projectDialog.id
        ? { ...item, name, description: projectDescription.trim() }
        : item))
    } else {
      const project = { id: createProjectId(), name, description: projectDescription.trim(), createdAt: new Date().toISOString() }
      setProjects((items) => [project, ...items])
      setProjectsOpen(true)
      navigate(`/projects/${project.id}`)
    }
    setProjectDialog(undefined)
  }

  function deleteProject(project) {
    if (!window.confirm(`Delete the project "${project.name}"? This cannot be undone.`)) return
    setProjects((items) => items.filter((item) => item.id !== project.id))
    setProjectMenu(null)
    if (location.pathname === `/projects/${project.id}`) navigate('/')
  }

  return (
    <div className={`flex min-h-screen ${isProjectPage ? 'bg-[#0b1020] text-slate-100' : 'bg-slate-50 text-slate-800'}`}>
      {isMobileOpen && (
        <button
          type="button"
          aria-label="Close navigation menu"
          onClick={() => setIsMobileOpen(false)}
          className="fixed inset-0 z-40 bg-slate-950/40 backdrop-blur-[1px] md:hidden"
        />
      )}

      <aside
        id="user-sidebar"
        aria-label="User navigation"
        style={{ '--sidebar-width': `${sidebarWidth}px` }}
        className={`fixed inset-y-0 left-0 z-50 flex h-screen h-dvh shrink-0 w-72 flex-col overflow-hidden border-r border-slate-200 bg-white shadow-xl transition-[width,transform] duration-200 ease-out md:relative md:z-auto md:w-[var(--sidebar-width)] md:translate-x-0 md:shadow-none ${
          isMobileOpen ? 'translate-x-0' : '-translate-x-full'
        } ${isResizing ? 'md:select-none md:transition-none' : ''}`}
      >
        {/* Pinned top section: brand header */}
        <div className={`flex h-16 shrink-0 items-center border-b border-slate-200 ${
          isCompact ? 'justify-center px-2' : 'gap-3 px-5'
        }`}>
          <NavLink to="/" aria-label="TopicDoc Finder home" onClick={() => setIsMobileOpen(false)} className="flex min-w-0 items-center gap-3 rounded-lg focus-visible:outline-2 focus-visible:outline-indigo-500">
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl bg-indigo-600 text-white"><BookOpen size={20} /></div>
            {showBrand && <span className="min-w-0 whitespace-nowrap text-lg font-bold tracking-tight">TopicDoc <span className="text-indigo-600">Finder</span></span>}
          </NavLink>
          <button
            type="button"
            onClick={() => setIsMobileOpen(false)}
            aria-label="Close navigation menu"
            className="ml-auto rounded-lg p-2 text-slate-500 transition hover:bg-slate-100 md:hidden"
          >
            <X size={19} />
          </button>
        </div>

        {/* Scrollable middle section: navigation (only this area scrolls) */}
        <nav className={`flex-1 min-h-0 overflow-x-hidden overflow-y-auto py-6 ${isCompact ? 'px-2' : 'px-3'}`}>
          {!isCompact && (
            <p className="mb-3 whitespace-nowrap px-3 text-xs font-semibold uppercase tracking-wider text-slate-400">
              Workspace
            </p>
          )}
          <NavLink
            to="/"
            end
            title={isCompact ? 'Knowledge Base Search' : undefined}
            aria-label="Knowledge Base Search"
            onClick={() => setIsMobileOpen(false)}
            className={({ isActive }) =>
              `flex min-h-11 items-center rounded-lg text-sm font-medium transition-colors ${
                isCompact ? 'justify-center px-0' : 'gap-3 px-3'
              } ${
                isActive
                  ? 'bg-indigo-50 text-indigo-700'
                  : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'
              }`
            }
          >
            <Search size={19} className="shrink-0" />
            {!isCompact && <span className="min-w-0 truncate">Knowledge Base Search</span>}
          </NavLink>
          {[
            { to: '/paper-analysis', label: 'Paper Analysis', Icon: FileSearch },
            { to: '/paper-gap-analyzer', label: 'Paper Gap Analyzer', Icon: WandSparkles },
            { to: '/cross-paper-analysis', label: 'Cross Paper Analysis', Icon: GitCompareArrows },
          ].map(({ to, label, Icon }) => (
            <NavLink
              key={to}
              to={to}
              title={isCompact ? label : undefined}
              aria-label={label}
              onClick={() => setIsMobileOpen(false)}
              className={({ isActive }) =>
                `mt-1 flex min-h-11 items-center rounded-lg text-sm font-medium transition-colors ${
                  isCompact ? 'justify-center px-0' : 'gap-3 px-3'
                } ${isActive ? 'bg-indigo-50 text-indigo-700' : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'}`
              }
            >
              <Icon size={19} className="shrink-0" />
              {!isCompact && <span className="min-w-0 truncate">{label}</span>}
            </NavLink>
          ))}

          <div className="mt-6 border-t border-slate-100 pt-4">
            <div className={`flex items-center ${isCompact ? 'justify-center' : 'justify-between px-2'}`}>
              <button type="button" onClick={() => setProjectsOpen((open) => !open)} aria-expanded={projectsOpen} title={isCompact ? 'Projects' : undefined} className={`flex min-h-9 items-center rounded-lg text-sm font-semibold text-slate-700 hover:bg-slate-100 ${isCompact ? 'justify-center px-2' : 'gap-2'}`}>
                {projectsOpen ? <ChevronDown size={16} className="text-slate-400" /> : <ChevronRight size={16} className="text-slate-400" />}
                {!isCompact && <span>Projects</span>}
              </button>
              <button type="button" onClick={() => openProjectDialog()} title="Create project" aria-label="Create project" className="rounded-lg p-2 text-slate-500 opacity-70 transition hover:bg-indigo-50 hover:text-indigo-700 hover:opacity-100"><Plus size={17} /></button>
            </div>
            {projectsOpen && <div className="mt-1 space-y-1">
              {projects.map((project) => <div key={project.id} className="group relative">
                <NavLink to={`/projects/${project.id}`} title={isCompact ? project.name : undefined} aria-label={project.name} onClick={() => setIsMobileOpen(false)} className={({ isActive }) => `flex min-h-10 items-center rounded-lg text-sm transition ${isCompact ? 'justify-center px-0' : 'gap-2 px-2'} ${isActive ? 'bg-indigo-50 font-medium text-indigo-700' : 'text-slate-600 hover:bg-slate-100 hover:text-slate-900'}`}>
                  <Folder size={16} className="shrink-0 text-slate-400 group-hover:text-indigo-500" />
                  {!isCompact && <span className="min-w-0 flex-1 truncate pr-12">{project.name}</span>}
                </NavLink>
                {!isCompact && <div className="absolute right-1 top-1/2 flex -translate-y-1/2 items-center gap-0.5 rounded-md bg-white pl-1 opacity-0 shadow-sm transition group-hover:opacity-100 group-focus-within:opacity-100">
                  <button type="button" title="Create project" aria-label={`Create project from ${project.name}`} onClick={() => openProjectDialog()} className="rounded p-1.5 text-slate-400 hover:bg-indigo-50 hover:text-indigo-700"><Plus size={14} /></button>
                  <button type="button" title="Project options" aria-label={`Options for ${project.name}`} aria-expanded={projectMenu === project.id} onClick={() => setProjectMenu((current) => current === project.id ? null : project.id)} className="rounded p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"><MoreHorizontal size={15} /></button>
                  {projectMenu === project.id && <div className="absolute right-0 top-full z-30 mt-1 w-36 rounded-xl border border-slate-200 bg-white p-1 shadow-xl">
                    <button type="button" onClick={() => openProjectDialog(project)} className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left text-xs text-slate-700 hover:bg-slate-50"><Pencil size={14} /> Rename</button>
                    <button type="button" onClick={() => deleteProject(project)} className="flex w-full items-center gap-2 rounded-lg px-2.5 py-2 text-left text-xs text-red-600 hover:bg-red-50"><Trash2 size={14} /> Delete</button>
                  </div>}
                </div>}
              </div>)}
              {!projects.length && !isCompact && <p className="px-3 py-2 text-xs leading-5 text-slate-400">Your research projects will appear here.</p>}
            </div>}
          </div>
        </nav>

        {/* Pinned bottom section: footer actions */}
        <div className={`shrink-0 border-t border-slate-200 py-3 ${isCompact ? 'px-2' : 'px-3'}`}>
          <div
            className={`rounded-xl border border-slate-200 bg-slate-50 p-3 ${
              isCompact ? 'flex justify-center border-0 bg-transparent p-0' : ''
            }`}
            title={isCompact ? 'Knowledge Base' : undefined}
          >
            <BookOpen size={19} className={`shrink-0 text-indigo-600 ${isCompact ? 'block' : 'hidden'}`} />
            {!isCompact && (
              <div>
                <p className="text-sm font-medium text-slate-700">Knowledge Base</p>
                <p className="mt-1 text-xs text-slate-500">Search indexed research documents.</p>
              </div>
            )}
          </div>
        </div>

        <div
          role="separator"
          aria-label="Resize sidebar"
          aria-orientation="vertical"
          aria-valuemin={MIN_SIDEBAR_WIDTH}
          aria-valuemax={MAX_SIDEBAR_WIDTH}
          aria-valuenow={Math.round(sidebarWidth)}
          tabIndex={0}
          onPointerDown={handleResizePointerDown}
          onPointerMove={handleResizePointerMove}
          onPointerUp={() => setIsResizing(false)}
          onPointerCancel={() => setIsResizing(false)}
          onDoubleClick={() => setSidebarWidth(DEFAULT_SIDEBAR_WIDTH)}
          onKeyDown={(event) => {
            if (event.key === 'ArrowLeft') setSidebarWidth((w) => Math.max(MIN_SIDEBAR_WIDTH, w - 12))
            if (event.key === 'ArrowRight') setSidebarWidth((w) => Math.min(MAX_SIDEBAR_WIDTH, w + 12))
          }}
          className="group absolute right-[-5px] top-0 z-30 hidden h-full w-[10px] cursor-col-resize touch-none md:block"
          title="Drag to resize or collapse · Double-click to reset"
        >
          <span className="absolute inset-y-0 left-[4px] w-[2px] bg-transparent transition-colors group-hover:bg-indigo-400 group-focus-visible:bg-indigo-500" />
        </div>
      </aside>

      <div className="flex min-h-screen min-w-0 flex-1 flex-col">
        <header className={`flex h-16 shrink-0 items-center justify-between border-b px-4 sm:px-6 lg:px-8 ${isProjectPage ? 'border-slate-200 bg-white' : 'border-slate-200 bg-white'}`}>
          <div className="flex min-w-0 items-center gap-3">
            <button
              type="button"
              onClick={() => setIsMobileOpen(true)}
              aria-label="Open navigation menu"
              aria-expanded={isMobileOpen}
              aria-controls="user-sidebar"
              className={`rounded-lg p-2 transition md:hidden ${isProjectPage ? 'text-slate-600 hover:bg-slate-100' : 'text-slate-600 hover:bg-slate-100'}`}
            >
              <Menu size={21} />
            </button>
            <button
              type="button"
              onClick={toggleSidebar}
              aria-label={isCollapsed ? 'Expand sidebar' : 'Collapse sidebar'}
              aria-expanded={!isCollapsed}
              aria-controls="user-sidebar"
              className={`hidden rounded-lg p-2 transition md:inline-flex ${isProjectPage ? 'text-slate-600 hover:bg-slate-100' : 'text-slate-600 hover:bg-slate-100'}`}
            >
              {isCollapsed ? <PanelLeftOpen size={20} /> : <PanelLeftClose size={20} />}
            </button>
            <p className="truncate text-sm font-medium text-slate-600">{isProjectPage ? 'Project workspace' : 'Research Knowledge Base'}</p>
          </div>
          {!isProjectPage && <div className="flex shrink-0 items-center gap-2 text-sm text-slate-500">
            <span className="h-2 w-2 rounded-full bg-green-500" />
            <span className="hidden sm:inline">Knowledge Base</span>
          </div>}
        </header>

        <main className={`min-w-0 flex-1 ${isProjectPage ? 'p-0' : 'p-4 sm:p-6 lg:p-8'}`}>
          <Outlet context={{ projects, setProjects }} />
        </main>
      </div>
      {projectDialog !== undefined && <ProjectDialog project={projectDialog} name={projectName} description={projectDescription} setName={setProjectName} setDescription={setProjectDescription} onClose={() => setProjectDialog(undefined)} onSubmit={saveProject} />}
    </div>
  )
}

function ProjectDialog({ project, name, description, setName, setDescription, onClose, onSubmit }) {
  return <div className="fixed inset-0 z-[70] flex items-center justify-center bg-slate-950/40 p-4" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose() }}>
    <form onSubmit={onSubmit} className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-5 shadow-2xl">
      <div className="mb-5 flex items-start justify-between"><div><p className="text-xs font-semibold uppercase tracking-wide text-indigo-600">Workspace</p><h2 className="mt-1 text-xl font-semibold text-slate-900">{project ? 'Edit project' : 'New project'}</h2></div><button type="button" onClick={onClose} aria-label="Close dialog" className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100"><CloseIcon size={18} /></button></div>
      <label className="block text-sm font-medium text-slate-700">Project name<input autoFocus maxLength={80} value={name} onChange={(event) => setName(event.target.value)} placeholder="e.g. AI in Healthcare" className="mt-1.5 w-full rounded-xl border border-slate-300 px-3 py-2.5 text-sm outline-none transition focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100" /></label>
      <label className="mt-4 block text-sm font-medium text-slate-700">Description <span className="font-normal text-slate-400">(optional)</span><textarea maxLength={300} rows={3} value={description} onChange={(event) => setDescription(event.target.value)} placeholder="What are you researching?" className="mt-1.5 w-full resize-none rounded-xl border border-slate-300 px-3 py-2.5 text-sm outline-none transition focus:border-indigo-400 focus:ring-4 focus:ring-indigo-100" /></label>
      <div className="mt-5 flex justify-end gap-2"><button type="button" onClick={onClose} className="rounded-lg px-3.5 py-2 text-sm font-medium text-slate-600 hover:bg-slate-100">Cancel</button><button type="submit" disabled={!name.trim()} className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:cursor-not-allowed disabled:bg-indigo-300">{project ? 'Save changes' : 'Create project'}</button></div>
    </form>
  </div>
}