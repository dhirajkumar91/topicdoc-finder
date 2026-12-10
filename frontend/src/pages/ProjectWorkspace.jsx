import { useEffect, useMemo, useRef, useState } from 'react'
import { Link, useOutletContext, useParams } from 'react-router-dom'
import {
  Activity, AlertCircle, ArrowUp, BookOpen, ChevronDown,
  FileText, FolderOpen, LoaderCircle,
  Paperclip, Plus, Sparkles, Star, X,
} from 'lucide-react'
import { analyzeAcrossPapers, analyzePaper, analyzeResearchGaps } from '../services/analysisService'

const PROJECT_GAP_CONFIG = {
  gap_discovery: { enabled: true, dimensions: ['architectural', 'algorithmic', 'methodological', 'dataset', 'evaluation', 'scalability', 'security', 'explainability', 'application', 'theoretical', 'integration', 'reproducibility'], selection_mode: 'all' },
  multi_dimensional_investigation: { enabled: true, strategy: 'automatic', combinations: [] },
  minimum_gap_target: 4,
}

function openProjectDb() {
  return new Promise((resolve, reject) => {
    const request = window.indexedDB.open('topicdoc-project-library', 1)
    request.onupgradeneeded = () => {
      const db = request.result
      if (!db.objectStoreNames.contains('papers')) {
        const store = db.createObjectStore('papers', { keyPath: 'id' })
        store.createIndex('projectId', 'projectId', { unique: false })
      }
    }
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })
}

async function savePaperFile(projectId, file) {
  const db = await openProjectDb()
  const record = { id: `${projectId}:${file.name}:${file.lastModified}:${file.size}`, projectId, name: file.name, type: file.type, lastModified: file.lastModified, blob: file }
  await new Promise((resolve, reject) => {
    const request = db.transaction('papers', 'readwrite').objectStore('papers').put(record)
    request.onsuccess = resolve
    request.onerror = () => reject(request.error)
  })
  db.close()
  return { id: record.id, file }
}

async function readProjectPapers(projectId) {
  const db = await openProjectDb()
  const rows = await new Promise((resolve, reject) => {
    const request = db.transaction('papers', 'readonly').objectStore('papers').index('projectId').getAll(projectId)
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error)
  })
  db.close()
  return rows.map((row) => ({ id: row.id, file: new File([row.blob], row.name, { type: row.type || 'application/pdf', lastModified: row.lastModified }), analysis: null }))
}

function removeSavedPaper(id) {
  return openProjectDb().then((db) => new Promise((resolve, reject) => {
    const request = db.transaction('papers', 'readwrite').objectStore('papers').delete(id)
    request.onsuccess = () => { db.close(); resolve() }
    request.onerror = () => { db.close(); reject(request.error) }
  }))
}

function titleFor(value) {
  return String(value || '').replaceAll('_', ' ').replace(/\b\w/g, (letter) => letter.toUpperCase())
}

function ReportContent({ value }) {
  if (value == null) return <p className="text-sm text-slate-400">No analysis details yet.</p>
  if (typeof value !== 'object') return <p className="whitespace-pre-wrap text-sm leading-6 text-slate-300">{String(value)}</p>
  if (Array.isArray(value)) return <div className="space-y-2">{value.map((item, index) => <article key={index} className="rounded-lg border border-white/10 bg-white/[0.035] p-3"><ReportContent value={item} /></article>)}</div>
  return <div className="space-y-4">{Object.entries(value).map(([key, child]) => {
    if (child == null || child === '' || (Array.isArray(child) && !child.length)) return null
    return <section key={key}><h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-cyan-300">{titleFor(key)}</h4><ReportContent value={child} /></section>
  })}</div>
}

export default function ProjectWorkspace() {
  const { projectId } = useParams()
  const { projects } = useOutletContext()
  const project = projects.find((item) => item.id === projectId)
  const fileInput = useRef(null)
  const [papers, setPapers] = useState([])
  const [selectedPaperId, setSelectedPaperId] = useState(null)
  const [activeTab, setActiveTab] = useState('documents')
  const [chatInput, setChatInput] = useState('')
  const [chatMessages, setChatMessages] = useState([])
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [report, setReport] = useState(null)
  const [reportKind, setReportKind] = useState('')
  const [webSearch, setWebSearch] = useState(true)
  const [scope, setScope] = useState('Project')
  const [gapPanelOpen, setGapPanelOpen] = useState(true)
  const [savedNote, setSavedNote] = useState(false)

  useEffect(() => {
    let active = true
    readProjectPapers(projectId).then((items) => {
      if (!active) return
      setPapers(items)
      if (items[0]) setSelectedPaperId(items[0].id)
    }).catch(() => {
      if (active) setError('Project paper storage is unavailable in this browser.')
    })
    return () => { active = false }
  }, [projectId])

  const selectedPaper = papers.find((paper) => paper.id === selectedPaperId)
  const gaps = useMemo(() => {
    const reportData = report?.report ?? report
    const possible = reportData?.potential_research_gaps ?? reportData?.research_gaps ?? reportData?.gaps
    return Array.isArray(possible) ? possible : []
  }, [report])

  if (!project) return <div className="flex min-h-[70vh] items-center justify-center bg-slate-950 p-8 text-center text-white"><div><FolderOpen size={34} className="mx-auto text-slate-500" /><h1 className="mt-4 text-xl font-semibold">Project not found</h1><p className="mt-2 text-sm text-slate-400">This project may have been removed from this browser.</p><Link to="/" className="mt-5 inline-flex rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold">Back to Knowledge Base Search</Link></div></div>

  async function addPapers(fileList) {
    const added = Array.from(fileList || []).filter((file) => file.name.toLowerCase().endsWith('.pdf') && file.size <= 50 * 1024 * 1024)
    if (!added.length) { setError('Choose a PDF file under 50 MB.'); return }
    const newPapers = added.filter((file) => !papers.some((paper) => paper.file.name === file.name && paper.file.size === file.size)).map((file) => ({ id: `${projectId}:${file.name}:${file.lastModified}:${file.size}`, file, analysis: null }))
    setPapers((items) => [...items, ...newPapers])
    if (!selectedPaperId && newPapers[0]) setSelectedPaperId(newPapers[0].id)
    setError('')
    try {
      await Promise.all(newPapers.map((paper) => savePaperFile(projectId, paper.file)))
    } catch {
      setError('Could not save these PDFs in this browser. Check available storage and try again.')
    }
  }

  async function runAction(action, question = '') {
    if (!papers.length || loading) return
    if (action === 'cross' && papers.length < 2) {
      setError('Add at least two papers for cross-paper analysis.');
      return
    }
    setLoading(true); setError('')
    try {
      let resultData
      let kind
      if (action === 'paper') {
        const target = selectedPaper || papers[0]
        resultData = await analyzePaper(target.file)
        setPapers((items) => items.map((paper) => paper.id === target.id ? { ...paper, analysis: resultData.report } : paper))
        kind = 'Paper Analysis'
      } else if (action === 'gaps') {
        resultData = await analyzeResearchGaps(papers.map((paper) => paper.file), PROJECT_GAP_CONFIG)
        kind = 'Research Gaps'
      } else {
        resultData = await analyzeAcrossPapers(papers.map((paper) => paper.file))
        kind = 'Cross Paper Comparison'
      }
      setReport(resultData); setReportKind(kind); setActiveTab(action === 'cross' ? 'comparison' : 'analysis')
      if (question) setChatMessages((items) => [...items, { question, answer: `${kind} completed using ${papers.length} project paper${papers.length === 1 ? '' : 's'}. Open the Analysis Detail or Comparison tab to review the full report.` }])
    } catch (requestError) {
      setError(requestError.message || 'The project analysis could not be completed.')
      if (question) setChatMessages((items) => [...items, { question, answer: requestError.message || 'The analysis could not be completed.' }])
    } finally { setLoading(false) }
  }

  function sendQuestion(event) {
    event.preventDefault()
    const question = chatInput.trim()
    if (!question || !papers.length || loading) return
    setChatInput('')
    const lower = question.toLowerCase()
    const action = /gap|limitation|opportunit|future|unexplor/i.test(lower) ? 'gaps' : papers.length > 1 ? 'cross' : 'paper'
    runAction(action, question)
  }

  const activeReport = report?.report ?? report

  return <div className="project-workspace flex min-h-[calc(100vh-4rem)] w-full min-w-0 max-w-full flex-col overflow-hidden bg-slate-50 text-slate-800">
    <header className="flex min-h-[62px] flex-wrap items-center justify-between gap-3 border-b border-slate-700/70 bg-[#101629] px-5 py-3">
      <div className="flex min-w-0 items-center gap-3"><h1 className="truncate text-lg font-semibold tracking-tight text-white sm:text-xl">{project.name}</h1><span className="hidden items-center gap-2 rounded-full border border-slate-700 bg-slate-800/70 px-3 py-1 text-[11px] text-slate-300 sm:inline-flex"><span className="h-2 w-2 rounded-full bg-cyan-400" />Active Project <span className="text-slate-500">·</span> {papers.length} Papers <span className="text-slate-500">·</span> {gaps.length} Gaps</span></div>
    </header>

    <div className="flex min-h-0 min-w-0 flex-1 flex-col lg:flex-row">
      <section className="flex min-h-[620px] min-w-0 flex-1 flex-col border-b border-slate-200 lg:min-h-0 lg:border-b-0 lg:border-r">
        <div className="flex flex-1 flex-col items-center justify-center overflow-y-auto px-5 py-8">
          {chatMessages.length === 0 && !report ? <div className="max-w-xl text-center"><div className="relative mx-auto flex h-20 w-20 items-center justify-center rounded-[26px] border border-cyan-300/20 bg-cyan-400/[0.07] text-cyan-300 shadow-[0_0_60px_rgba(34,211,238,0.09)]"><Sparkles size={34} /><span className="absolute -right-1 -top-1 rounded-full bg-cyan-300 p-1 text-slate-950"><Plus size={12} /></span></div><h2 className="mt-5 text-3xl font-semibold tracking-tight text-slate-200">Research Helper</h2><p className="mt-3 text-sm leading-6 text-slate-500">Ask about your project papers, compare findings, or identify research gaps.</p><p className="mt-10 flex items-center justify-center gap-2 text-xs text-slate-500"><Activity size={14} className="text-cyan-400" />Workspace ready{papers.length ? ` · ${papers.length} project papers loaded` : ' · Add papers to get started'}</p></div>
            : <div className="my-auto w-full max-w-3xl space-y-5 py-8">{chatMessages.map((message, index) => <div key={index} className="space-y-3"><div className="ml-auto max-w-[85%] rounded-2xl rounded-br-md border border-indigo-400/20 bg-indigo-500/10 px-4 py-3 text-sm leading-6 text-slate-200">{message.question}</div><div className="max-w-[90%] rounded-2xl rounded-bl-md border border-cyan-300/10 bg-slate-800/60 px-4 py-3 text-sm leading-6 text-slate-300"><Sparkles size={15} className="mb-2 text-cyan-300" />{message.answer}</div></div>)}{report && <div className="rounded-2xl border border-slate-700 bg-slate-900/70 p-4"><p className="text-xs font-semibold uppercase tracking-wide text-cyan-300">Latest report · {reportKind}</p><p className="mt-2 text-sm text-slate-400">Review the full structured output in the right panel.</p><button type="button" onClick={() => setActiveTab(reportKind.includes('Comparison') ? 'comparison' : 'analysis')} className="mt-3 inline-flex items-center gap-2 text-sm font-medium text-cyan-300 hover:text-cyan-200">Open report <ArrowUp className="rotate-45" size={15} /></button></div>}</div>}
        </div>

        <div className="border-t border-cyan-400/30 bg-[#101629] p-2 sm:px-3 sm:pb-3">
          <form onSubmit={sendQuestion} className="rounded-xl border border-cyan-400/60 bg-[#111a2b] p-2 shadow-[0_0_20px_rgba(34,211,238,0.06)]">
            <textarea value={chatInput} onChange={(event) => setChatInput(event.target.value)} onKeyDown={(event) => { if (event.key === 'Enter' && !event.shiftKey) { event.preventDefault(); sendQuestion(event) } }} rows={2} placeholder={papers.length ? `Ask about ${project.name}… (e.g., Which gap should I prioritize?)` : 'Add project papers to ask your research assistant…'} className="w-full resize-none bg-transparent px-2 py-1.5 text-sm text-slate-100 outline-none placeholder:text-slate-500" />
            <div className="flex flex-wrap items-center gap-1.5 border-t border-slate-700/70 pt-2">
              <button type="button" onClick={() => runAction('cross')} disabled={papers.length < 2 || loading} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-2.5 py-2 text-xs text-slate-300 hover:border-cyan-300/40 hover:bg-white/5 disabled:opacity-40"><ArrowUp className="rotate-45 text-cyan-300" size={14} />Compare Papers</button>
              <button type="button" onClick={() => fileInput.current?.click()} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-2.5 py-2 text-xs text-slate-300 hover:border-cyan-300/40 hover:bg-white/5"><Paperclip size={14} />Upload Paper</button>
              <button type="button" onClick={() => setSavedNote(true)} className="inline-flex items-center gap-1.5 rounded-lg border border-slate-700 px-2.5 py-2 text-xs text-slate-300 hover:border-amber-300/40 hover:bg-white/5"><Star size={14} className="text-amber-300" />{savedNote ? 'Note Saved' : 'Save Note'}</button>
              <span className="hidden h-6 w-px bg-slate-700 sm:block" />
              <label className="flex items-center gap-1.5 px-1 text-xs text-slate-400">Scope:<select value={scope} onChange={(event) => setScope(event.target.value)} className="bg-transparent font-medium text-slate-200 outline-none"><option className="bg-slate-900">Project</option><option className="bg-slate-900">Paper</option><option className="bg-slate-900">General</option></select><ChevronDown size={12} /></label>
              <button type="button" onClick={() => setWebSearch((enabled) => !enabled)} className="ml-auto inline-flex items-center gap-2 px-2 py-1.5 text-xs text-slate-300">Web Search<span className={`relative h-5 w-9 rounded-full transition ${webSearch ? 'bg-cyan-500' : 'bg-slate-600'}`}><span className={`absolute top-0.5 h-4 w-4 rounded-full bg-white transition ${webSearch ? 'left-[18px]' : 'left-0.5'}`} /></span></button>
              <button type="submit" disabled={!chatInput.trim() || !papers.length || loading} className="inline-flex min-h-10 items-center justify-center gap-2 rounded-lg bg-gradient-to-r from-violet-600 to-cyan-500 px-4 text-sm font-semibold text-white shadow-lg shadow-cyan-950/30 hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-40">{loading ? <LoaderCircle size={17} className="animate-spin" /> : <><Sparkles size={15} />Ask AI / Send</>}</button>
            </div>
          </form>
          <input ref={fileInput} type="file" accept="application/pdf,.pdf" multiple className="hidden" onChange={(event) => { addPapers(event.target.files); event.target.value = '' }} />
          {error && <p role="alert" className="mt-2 flex items-center gap-2 px-2 text-xs text-rose-300"><AlertCircle size={14} />{error}</p>}
        </div>
      </section>

      <aside className="relative flex w-full min-w-0 shrink-0 flex-col border-slate-200 bg-white lg:w-[340px] lg:border-l xl:w-[390px]">
        <div className="flex h-12 shrink-0 border-b border-slate-700/70">
          {[['documents', 'Document List'], ['analysis', 'Analysis Detail'], ['comparison', 'Comparison']].map(([id, label]) => <button type="button" key={id} onClick={() => setActiveTab(id)} className={`relative flex-1 px-2 text-xs font-medium transition ${activeTab === id ? 'text-cyan-300' : 'text-slate-400 hover:text-slate-200'}`}>{label}{activeTab === id && <span className="absolute inset-x-2 bottom-0 h-0.5 bg-cyan-400" />}</button>)}
        </div>

        {activeTab === 'documents' ? <div className="min-h-[420px] flex-1 overflow-y-auto p-3 pb-56 lg:min-h-0">
          <div className="flex items-center justify-between rounded-t-xl border border-slate-700 bg-slate-800/80 px-3 py-3 text-xs font-medium text-slate-300"><span className="flex items-center gap-2"><FileText size={14} />Paper <span className="text-cyan-300">↑</span></span><span>Status</span></div>
          <div className="rounded-b-xl border-x border-b border-slate-700">
            {papers.map((paper, index) => <div key={paper.id} className={`flex items-center gap-2 border-b border-slate-800 px-3 py-3 last:border-0 ${selectedPaperId === paper.id ? 'bg-cyan-400/[0.07]' : 'hover:bg-white/[0.03]'}`}><button type="button" onClick={() => { setSelectedPaperId(paper.id); setActiveTab('analysis') }} className="min-w-0 flex-1 text-left"><span className="flex items-center gap-2 text-sm text-slate-200"><FileText size={15} className="shrink-0 text-slate-500" /><span className="truncate">{paper.file.name}</span></span><span className="mt-1 block truncate pl-[23px] text-[11px] text-slate-500">Paper {index + 1} · PDF · {(paper.file.size / 1024 / 1024).toFixed(1)} MB</span></button><span className={`shrink-0 rounded-full px-2 py-1 text-[10px] font-medium ${paper.analysis ? 'bg-emerald-400/15 text-emerald-300' : 'bg-slate-700 text-slate-400'}`}>{paper.analysis ? 'Analyzed' : 'Added'}</span><button type="button" onClick={() => { setPapers((items) => items.filter((item) => item.id !== paper.id)); removeSavedPaper(paper.id).catch(() => setError('Could not remove the saved PDF.')) }} title="Remove from this project" className="rounded p-1 text-slate-500 hover:bg-rose-400/10 hover:text-rose-300"><X size={14} /></button></div>)}
            {!papers.length && <div className="px-4 py-10 text-center"><FileText size={22} className="mx-auto text-slate-600" /><p className="mt-3 text-sm text-slate-400">No project papers yet</p><p className="mt-1 text-xs text-slate-500">Upload PDFs to begin your project.</p></div>}
          </div>
          <button type="button" onClick={() => fileInput.current?.click()} className="mt-3 flex w-full items-center justify-center gap-2 rounded-xl border border-dashed border-slate-700 py-3 text-xs font-medium text-slate-400 hover:border-cyan-400/50 hover:text-cyan-300"><Plus size={15} />Add papers to project</button>
        </div> : <div className="min-h-[420px] flex-1 overflow-y-auto p-4 lg:min-h-0">
          <div className="mb-4 flex items-center justify-between"><div><p className="text-xs font-semibold uppercase tracking-wide text-cyan-300">{activeTab === 'comparison' ? 'Cross paper synthesis' : selectedPaper?.file.name || reportKind || 'Paper analysis'}</p><h2 className="mt-1 text-base font-semibold text-white">{activeTab === 'comparison' ? 'Comparison report' : 'Analysis details'}</h2></div>{loading && <LoaderCircle size={17} className="animate-spin text-cyan-300" />}</div>
          {activeTab === 'analysis' && selectedPaper?.analysis ? <ReportContent value={selectedPaper.analysis} /> : report && (activeTab === 'comparison' ? reportKind.includes('Comparison') || reportKind.includes('Gaps') : true) ? <ReportContent value={activeReport} /> : <div className="rounded-xl border border-dashed border-slate-700 p-6 text-center"><BookOpen size={22} className="mx-auto text-slate-600" /><p className="mt-3 text-sm text-slate-400">Nothing to show yet</p><p className="mt-1 text-xs leading-5 text-slate-500">{papers.length ? 'Select a paper or run an analysis to see its report here.' : 'Add project papers, then analyze or compare them.'}</p>{papers.length > 0 && <button type="button" onClick={() => runAction(papers.length > 1 ? 'cross' : 'paper')} className="mt-4 rounded-lg bg-cyan-500/15 px-3 py-2 text-xs font-semibold text-cyan-300 hover:bg-cyan-500/25">Run analysis</button>}</div>}
        </div>}

        {activeTab === 'documents' && <div className="absolute inset-x-3 bottom-3 z-10 rounded-2xl border border-slate-700 bg-[#121a2d]/95 p-3 shadow-2xl backdrop-blur-xl">
          <div className="mb-2 flex items-center justify-between"><h2 className="text-xs font-semibold text-slate-200">Gap Dashboard</h2><button type="button" onClick={() => setGapPanelOpen((open) => !open)} aria-label={gapPanelOpen ? 'Collapse gap dashboard' : 'Expand gap dashboard'} className="rounded p-1 text-slate-500 hover:bg-white/5 hover:text-white">{gapPanelOpen ? <X size={14} /> : <ChevronDown size={14} />}</button></div>
          {gapPanelOpen && <div className="max-h-40 space-y-2 overflow-y-auto">{gaps.length ? gaps.slice(0, 8).map((gap, index) => <article key={index} className="rounded-xl border border-slate-700 bg-white/[0.04] p-3"><p className="text-xs font-medium text-slate-200">GAP-{String(index + 1).padStart(2, '0')}: {gap.gap_title || gap.title || 'Research opportunity'}</p><p className="mt-1 line-clamp-2 text-[11px] leading-4 text-slate-400">{gap.gap_description || gap.description || gap.why_it_matters || 'Open the comparison report to see supporting details.'}</p>{gap.primary_dimension && <span className="mt-2 inline-flex rounded-full bg-slate-700 px-2 py-1 text-[10px] text-cyan-200">{titleFor(gap.primary_dimension)}</span>}</article>) : <div className="rounded-lg border border-slate-700/80 bg-white/[0.025] px-3 py-3 text-center"><p className="text-[11px] text-slate-400">Research gaps will appear here after analysis.</p><button type="button" disabled={papers.length === 0 || loading} onClick={() => runAction('gaps')} className="mt-2 text-[11px] font-medium text-cyan-300 hover:text-cyan-200 disabled:opacity-40">{papers.length > 1 ? 'Analyze gaps across papers' : papers.length === 1 ? 'Analyze gaps in this paper' : 'Add papers to start'}</button></div>}</div>}
        </div>}
      </aside>
    </div>
  </div>
}
