import { Layout, Quote, List, FileText } from 'lucide-react'

const SECTIONS = [
  { key: 'executive_synthesis', title: 'Overview', icon: Layout, color: 'text-indigo-700' },
  { key: 'key_findings_methods_quantitative_highlights', title: 'Key Findings & Methods', icon: Quote, color: 'text-emerald-700' },
  { key: 'research_gaps_limitations', title: 'Research Gaps & Limitations', icon: List, color: 'text-amber-700' },
  { key: 'actionable_research_directions', title: 'Actionable Research Directions', icon: FileText, color: 'text-purple-700' },
]

export default function DocumentSummaryBlock({ summary, loading = false }) {
  if (loading && !summary) {
    return (
      <div className="space-y-3" aria-busy="true" aria-label="Loading summary">
        {SECTIONS.slice(0, 2).map(({ key, title, icon: Icon, color }) => (
          <div key={key} className="rounded-lg border border-slate-200 bg-slate-50 p-4">
            <div className="flex items-center gap-2 mb-3">
              <Icon size={16} className={color} />
              <h4 className="text-sm font-semibold text-slate-800">{title}</h4>
              <span className="text-xs text-slate-400">generating…</span>
            </div>
            <div className="space-y-2">
              <div className="h-3 rounded bg-slate-200 animate-pulse" />
              <div className="h-3 rounded bg-slate-200 animate-pulse w-5/6" />
              <div className="h-3 rounded bg-slate-200 animate-pulse w-4/6" />
            </div>
          </div>
        ))}
      </div>
    )
  }

  if (!summary) {
    return <p className="text-sm text-slate-500 italic">No summary available for this document.</p>
  }
  return (
    <div className="space-y-3">
      {SECTIONS.map(({ key, title, icon: Icon, color }) => {
        const text = summary[key]
        if (!text || !String(text).trim()) return null
        return (
          <div key={key} className="rounded-lg border border-slate-200 bg-slate-50 p-4">
            <div className="flex items-center gap-2 mb-2">
              <Icon size={16} className={color} />
              <h4 className="text-sm font-semibold text-slate-800">{title}</h4>
            </div>
            <p className="text-sm text-slate-700 leading-6 whitespace-pre-wrap">{text}</p>
          </div>
        )
      })}
    </div>
  )
}
