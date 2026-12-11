import { useState } from 'react'
import { FileText, ChevronDown, ChevronUp, ExternalLink } from 'lucide-react'
import DocumentSummaryBlock from './DocumentSummaryBlock'
import DocumentTablesBlock from './DocumentTablesBlock'

export default function DocumentResultCard({ paper, tables, summaryLoading = false }) {
  const [expanded, setExpanded] = useState(false)
  const authors = Array.isArray(paper.authors) ? paper.authors.filter(a => a && String(a).trim() && String(a).trim() !== ',') : []
  const docTables = Array.isArray(paper.relevant_tables) && paper.relevant_tables.length
    ? paper.relevant_tables
    : (tables || []).filter(t => t.document_id === paper.document_id)
  const firstPassage = Array.isArray(paper.relevant_passages) ? paper.relevant_passages[0] : null
  const snippetText = firstPassage
    ? (Array.isArray(firstPassage.blocks) && firstPassage.blocks[0]?.text) || firstPassage.content || ''
    : ''

  return (
    <div className="bg-white border border-slate-200 rounded-2xl shadow-sm overflow-hidden">
      <div className="p-5 flex items-start gap-4">
        <div className="h-10 w-10 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center shrink-0">
          <FileText size={18} />
        </div>
        <div className="flex-1 min-w-0">
          <h3 className="text-lg font-semibold text-slate-900 leading-snug">{paper.title || 'Untitled Document'}</h3>
          <p className="mt-1 text-sm text-slate-500">
            {authors.length ? authors.join(', ') : 'Authors not listed'}
          </p>
          <div className="flex flex-wrap items-center gap-3 mt-2 text-xs text-slate-500">
            {paper && paper.published_date && <span>{(() => { try { return new Date(paper.published_date).toLocaleDateString() } catch (e) { return String(paper.published_date) } })()}</span>}
            {paper && paper.source_name && <span>· {paper.source_name}</span>}
          </div>
          {snippetText && (
            <p className="mt-3 text-sm leading-6 text-slate-600 line-clamp-3">{snippetText}</p>
          )}
        </div>
        <div className="flex flex-col items-end gap-2 shrink-0">
          {paper.pdf_url && (
            <a href={paper.pdf_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 rounded bg-white px-3 py-1.5 text-xs font-medium text-indigo-600 border border-indigo-100 hover:bg-indigo-50">
              <ExternalLink size={13} /> Open PDF
            </a>
          )}
          {paper.source_url && !paper.pdf_url && (
            <a href={paper.source_url} target="_blank" rel="noopener noreferrer" className="inline-flex items-center gap-1 rounded bg-white px-3 py-1.5 text-xs font-medium text-indigo-600 border border-indigo-100 hover:bg-indigo-50">
              <ExternalLink size={13} /> View Source
            </a>
          )}
          <button
            onClick={() => setExpanded(!expanded)}
            className="inline-flex items-center gap-1 text-sm font-medium text-indigo-600 hover:text-indigo-800"
          >
            {expanded ? <><ChevronUp size={16} /> Collapse</> : <><ChevronDown size={16} /> Expand</>}
          </button>
        </div>
      </div>
      {expanded && (
        <div className="border-t border-slate-100 p-5 space-y-5">
          <div>
            <h4 className="text-sm font-semibold text-slate-800 mb-2">Summary</h4>
            <DocumentSummaryBlock summary={paper.summary} loading={summaryLoading} />
          </div>
          <div>
            <h4 className="text-sm font-semibold text-slate-800 mb-2">Tables</h4>
            <DocumentTablesBlock tables={docTables} compactByDefault />
          </div>
        </div>
      )}
    </div>
  )
}
