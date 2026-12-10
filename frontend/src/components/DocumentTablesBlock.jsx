import { useState } from 'react'
import { ChevronDown, ChevronUp } from 'lucide-react'

// Split camelCase / PascalCase boundaries without touching numbers/formulas.
function spaceCamelCase(text) {
  return String(text)
    .replace(/([a-z])([A-Z])/g, '$1 $2')
    .replace(/([A-Z]+)([A-Z][a-z])/g, '$1 $2')
}

function looksLikeNumber(value) {
  if (value === null || value === undefined) return false
  const v = String(value).trim()
  if (!v) return false
  return /^-?\d[\d,.]*%?$/.test(v) || /^-?\d+\.?\d*$/.test(v)
}

// Determine per-column alignment: numeric columns right-align, others left.
function columnAlignments(headers, rows) {
  const n = headers.length
  const alignments = Array(n).fill('left')
  if (!Array.isArray(rows) || rows.length === 0) return alignments
  for (let ci = 0; ci < n; ci++) {
    let total = 0
    let numeric = 0
    for (const row of rows) {
      const cells = Array.isArray(row) ? row : Object.values(row || {})
      const v = cells[ci]
      if (v === null || v === undefined) continue
      const s = String(v).trim()
      if (!s || s === '—') continue
      total += 1
      if (looksLikeNumber(v)) numeric += 1
    }
    if (total > 0 && numeric / total >= 0.6) alignments[ci] = 'right'
  }
  return alignments
}

function fallbackHeader(h, index) {
  const label = String(h != null ? h : '').trim()
  if (!label || label === '—' || label === '*') {
    if (index === 0) return 'Group'
    if (index === 1) return 'Value'
    return `Metric ${index + 1}`
  }
  return label
}

function tokenKind(value) {
  const v = String(value).trim()
  if (!v) return 'empty'
  const dateTokens = v.split(/\s+/).filter((t) => /\d{1,2}[-/-]\d{1,2}[-/-]\d{2,4}/.test(t))
  if (dateTokens.length >= 2 && dateTokens.join(' ').length >= v.length * 0.6) return 'dates'
  const numTokens = v.split(/\s+/).filter((t) => /^-?\d[\d,.]*%?$/.test(t))
  if (numTokens.length >= 3 && numTokens.join(' ').length >= v.length * 0.6) return 'numbers'
  const upperTokens = v.split(/\s+/).filter((t) => /^[A-Z][A-Z0-9.,()&-]{2,}$/.test(t))
  if (upperTokens.length >= 3 && upperTokens.join(' ').length >= v.length * 0.5) return 'uppercase'
  return 'normal'
}

function renderCell(value, align) {
  if (value === null || value === undefined) return <span className="text-slate-400">—</span>
  const v = String(value).trim()
  if (v === '') return <span className="text-slate-400">—</span>

  const kind = tokenKind(v)
  const base = `break-words whitespace-pre-wrap leading-snug text-slate-700 ${align === 'right' ? 'tabular-nums text-right' : 'text-left'}`

  if (kind === 'normal') {
    return <span className={base}>{spaceCamelCase(v)}</span>
  }

  // Multi-item cell: compact wrapped chips, no trailing punctuation.
  const tokens = v.split(/\s+/).filter(Boolean)
  return (
    <div className="flex flex-wrap gap-1 content-start">
      {tokens.map((tok, idx) => (
        <span
          key={idx}
          className="inline-flex items-center gap-1 rounded bg-indigo-50 px-2 py-0.5 text-[11px] font-medium text-indigo-700 border border-indigo-100 whitespace-nowrap"
          title={tok}
        >
          {spaceCamelCase(tok.replace(/[.,;:]+$/, ''))}
        </span>
      ))}
    </div>
  )
}

function TableCard({ table, compactByDefault }) {
  const headers = Array.isArray(table.column_headers) ? table.column_headers : []
  const rows = Array.isArray(table.table_data) ? table.table_data : []
  const alignments = columnAlignments(headers, rows)
  // Each table card owns its own expand state at the top level of a component
  // so the hook is never called inside a render callback.
  const [expanded, setExpanded] = useState(!compactByDefault)
  const visible = expanded ? rows : rows.slice(0, 8)
  const isDense = rows.length > 8 || headers.some((h) => String(h).length > 28)

  return (
    <div className="rounded-xl border border-slate-200 overflow-hidden shadow-sm">
      <div className="px-4 py-2.5 bg-slate-50 border-b border-slate-100 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <span className="text-sm font-semibold text-slate-800">
            {table.table_title || 'Untitled table'}
          </span>
          {table.page_start ? (
            <span className="text-xs font-normal text-slate-500">p.{table.page_start}</span>
          ) : null}
        </div>
        {isDense && (
          <button
            onClick={() => setExpanded((prev) => !prev)}
            className="text-xs font-medium text-indigo-600 hover:text-indigo-800 flex items-center gap-1"
          >
            {expanded ? <><ChevronUp size={14} /> Compact</> : <><ChevronDown size={14} /> Show all ({rows.length})</>}
          </button>
        )}
      </div>
      <div className="overflow-x-auto">
        <table className="w-full min-w-full border-collapse text-sm">
          <thead>
            <tr className="bg-slate-100 sticky top-0 z-10 align-top">
              {headers.map((h, hi) => {
                const label = fallbackHeader(h, hi)
                const align = alignments[hi]
                return (
                  <th
                    key={hi}
                    className={[
                      'border-b border-slate-200 border-r border-slate-200 px-3 py-2 text-xs font-semibold text-slate-700',
                      'uppercase tracking-tighter last:border-r-0 sticky top-0 z-20 bg-slate-100 align-top',
                      align === 'right' ? 'text-right tabular-nums' : 'text-left',
                    ].join(' ')}
                    style={{ minWidth: '120px', maxWidth: '220px' }}
                  >
                    {spaceCamelCase(label)}
                  </th>
                )
              })}
            </tr>
          </thead>
          <tbody>
            {visible.map((row, ri) => {
              const cells = Array.isArray(row) ? row : Object.values(row || {})
              return (
                <tr
                  key={ri}
                  className={ri % 2 === 0 ? 'bg-white' : 'bg-slate-25/50 align-top'}
                >
                  {cells.map((cell, ci) => (
                    <td
                      key={ci}
                      className={[
                        'border-b border-slate-100 border-r border-slate-100 px-3 py-2 text-slate-700',
                        'whitespace-normal last:border-r-0 align-top',
                        alignments[ci] === 'right' ? 'tabular-nums text-right' : 'text-left',
                      ].join(' ')}
                      style={{ minWidth: '100px', maxWidth: '260px' }}
                    >
                      {renderCell(cell, alignments[ci])}
                    </td>
                  ))}
                </tr>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}

export default function DocumentTablesBlock({ tables, compactByDefault = false }) {
  const list = Array.isArray(tables) ? tables : []
  if (list.length === 0) {
    return <p className="text-sm text-slate-500 italic">No tables found for this document.</p>
  }
  return (
    <div className="space-y-5">
      {list.map((t, i) => (
        <TableCard key={t.table_id || i} table={t} compactByDefault={compactByDefault} />
      ))}
    </div>
  )
}
