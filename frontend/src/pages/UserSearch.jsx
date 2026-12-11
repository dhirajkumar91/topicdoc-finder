import { useEffect, useMemo, useRef, useState } from 'react'
import { flushSync } from 'react-dom'
import {
  Search,
  ChevronDown,
  ChevronUp,
  Loader2,
  Sparkles,
  ArrowUp,
  ArrowDown,
  ArrowDownUp,
  Table2,
  Layers,
  Plus,
  Check,
} from 'lucide-react'
import { getQueryTerms } from '../utils/highlight'
import { useNavigate, useOutletContext } from 'react-router-dom'
import { getDocumentSummary, searchKnowledgeBase } from '../services/searchService'
import { getActivity } from '../services/activityService'
import DocumentResultCard from '../components/DocumentResultCard'
import ErrorBoundary from '../components/ErrorBoundary'

const EXAMPLE_PROMPTS = [
  'Machine learning in healthcare',
  'Fake news detection benchmarks',
  'Robustness of clinical ML models',
  'COVID-19 case trends by state',
]


function AgentProgress({ steps }) {
  return (
    <ol className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs" aria-live="polite">
      {steps.map((step, index) => (
        <li key={step.label} className="flex items-center gap-2">
          {index > 0 && <span aria-hidden="true" className="h-px w-5 bg-slate-300" />}
          <span
            className={`inline-flex items-center gap-1.5 rounded-full px-2.5 py-1 font-medium ${
              step.state === 'done'
                ? 'bg-emerald-50 text-emerald-700'
                : step.state === 'active'
                  ? 'bg-indigo-50 text-indigo-700'
                  : 'bg-slate-100 text-slate-400'
            }`}
          >
            {step.state === 'done' && <Check size={12} />}
            {step.state === 'active' && <Loader2 size={12} className="animate-spin" />}
            {step.state === 'pending' && <span className="h-1.5 w-1.5 rounded-full bg-slate-300" />}
            <span className={step.state === 'active' ? 'text-shimmer' : undefined}>{step.label}</span>
          </span>
        </li>
      ))}
    </ol>
  )
}


function renderInlineEmphasis(text) {
  const parts = String(text).split(/(\*\*[^*]+\*\*|__[^_]+__)/g)

  return parts.map((part, index) => {
    const isMarkdownBold =
      (part.startsWith('**') && part.endsWith('**')) ||
      (part.startsWith('__') && part.endsWith('__'))

    if (isMarkdownBold) {
      return (
        <strong key={`emphasis-${index}`} className="font-bold text-slate-900">
          {part.slice(2, -2)}
        </strong>
      )
    }

    return <span key={`text-${index}`}>{part}</span>
  })
}

function isPassageHeading(line) {
  const text = line.trim()

  if (!text || text.length > 100) return false
  if (/^(?:[•●▪◦‣*-]|\(?\d{1,2}[.)])\s+/.test(text)) return false
  if (/[.!?;]$/.test(text)) return false

  // Explicit numbered headings, e.g. "2.1 Dataset" or "3 Results".
  if (/^\d+(?:\.\d+)*\.?\s+[A-Z]/.test(text)) return true

  // Common academic section/subsection labels.
  if (/^(abstract|introduction|background|related work|literature review|materials and methods|material and methods|methods|methodology|experimental setup|dataset|data collection|results|discussion|key findings|limitations|future work|conclusion|conclusions|references|acknowledgements|acknowledgments)(\s|:|$)/i.test(text)) {
    return true
  }

  // Short title-like lines are likely headings in extracted PDF text.
  const words = text.split(/\s+/)
  const titleCaseWords = words.filter((word) =>
    /^[A-Z][A-Za-z0-9'’()/+-]*$/.test(word) ||
    /^(of|and|in|for|to|with|on|by|from|the|a|an)$/i.test(word)
  )

  return (
    words.length <= 9 &&
    titleCaseWords.length / words.length >= 0.75 &&
    !/[,]/.test(text)
  )
}

function getBulletContent(line) {
  const match = line.match(
    /^\s*(?:[•●▪◦‣]|[-–—]|\(?\d{1,2}[.)])\s+(.+)$/
  )

  return match ? match[1].trim() : null
}

function FormattedPassage({ content }) {
  if (typeof content !== 'string' || !content.trim()) return null

  const lines = content.replace(/\r\n?/g, '\n').split('\n')
  const blocks = []
  let paragraphLines = []

  const flushParagraph = () => {
    if (!paragraphLines.length) return

    const paragraph = paragraphLines
      .map((line) => line.trim())
      .filter(Boolean)
      .join(' ')

    if (paragraph) {
      blocks.push({ type: 'paragraph', text: paragraph })
    }

    paragraphLines = []
  }

  lines.forEach((rawLine) => {
    const line = rawLine.trim()

    if (!line) {
      flushParagraph()
      return
    }

    const bulletContent = getBulletContent(line)

    if (bulletContent !== null) {
      flushParagraph()
      blocks.push({ type: 'bullet', text: bulletContent })
      return
    }

    if (isPassageHeading(line)) {
      flushParagraph()
      blocks.push({ type: 'heading', text: line })
      return
    }

    paragraphLines.push(line)
  })

  flushParagraph()

  return (
    <div className="space-y-4 text-[15px] leading-8 text-slate-700">
      {blocks.map((block, index) => {
        if (block.type === 'heading') {
          return (
            <h5
              key={`heading-${index}`}
              className="pt-1 text-base font-bold leading-7 text-slate-900"
            >
              {renderInlineEmphasis(block.text)}
            </h5>
          )
        }

        if (block.type === 'bullet') {
          return (
            <div
              key={`bullet-${index}`}
              className="flex items-start gap-3 pl-1 text-[15px] font-semibold leading-7 text-slate-800"
            >
              <span
                aria-hidden="true"
                className="mt-[11px] h-2 w-2 shrink-0 rounded-full bg-indigo-500"
              />
              <p className="min-w-0 flex-1">
                {renderInlineEmphasis(block.text)}
              </p>
            </div>
          )
        }

        return (
          <p key={`paragraph-${index}`} className="text-justify leading-8">
            {renderInlineEmphasis(block.text)}
          </p>
        )
      })}
    </div>
  )
}



function renderPassageBlock(block, index) {
  const text = typeof block?.text === 'string' ? block.text.trim() : ''
  if (!text) return null

  switch (block.type) {
    case 'heading':
      return (
        <h5
          key={`structured-heading-${index}`}
          className="mt-5 first:mt-0 border-l-4 border-indigo-500 pl-3 text-base font-bold leading-7 text-slate-900"
        >
          {renderInlineEmphasis(text)}
        </h5>
      )

    case 'list_item': {
      const markerMatch = text.match(/^(?:[•●▪◦‣▪*-]|\(?\d{1,3}[.)]|[a-zA-Z][.)])\s+/)
      const itemText = markerMatch ? text.slice(markerMatch[0].length) : text
      return (
        <div
          key={`structured-list-${index}`}
          className="flex items-start gap-3 py-1 pl-2 text-[15px] leading-7 text-slate-700"
        >
          <span
            aria-hidden="true"
            className="mt-3 h-2 w-2 shrink-0 rounded-full bg-indigo-500"
          />
          <p className="min-w-0 flex-1">{renderInlineEmphasis(itemText)}</p>
        </div>
      )
    }

    case 'metadata':
      return (
        <aside
          key={`structured-metadata-${index}`}
          className="my-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs leading-6 text-slate-500"
        >
          {renderInlineEmphasis(text)}
        </aside>
      )

    case 'paragraph':
    default:
      return (
        <p
          key={`structured-paragraph-${index}`}
          className="text-[15px] leading-8 text-slate-700"
        >
          {renderInlineEmphasis(text)}
        </p>
      )
  }
}

function PassageDisplay({ passage, expanded, onToggle }) {
  const blocks = Array.isArray(passage.blocks)
    ? passage.blocks.filter((block) => block && typeof block.text === 'string' && block.text.trim())
    : []

  const hasStructuredBlocks = blocks.length > 0

  return (
    <div>
      <div className={expanded ? '' : 'relative max-h-[440px] overflow-hidden'}>
        {hasStructuredBlocks ? (
          <div className="space-y-3">
            {blocks.map((block, index) => renderPassageBlock(block, index))}
          </div>
        ) : (
          <FormattedPassage content={passage.content} />
        )}
        {!expanded && (
          <div className="pointer-events-none absolute inset-x-0 bottom-0 h-20 bg-gradient-to-t from-white via-white/95 to-transparent" />
        )}
      </div>

      {(hasStructuredBlocks || (passage.content || '').length > 1400) && (
        <button
          type="button"
          onClick={onToggle}
          className="mt-3 inline-flex items-center gap-2 rounded-lg border border-indigo-100 bg-indigo-50 px-3 py-2 text-sm font-semibold text-indigo-700 transition hover:bg-indigo-100"
        >
          {expanded ? (
            <>
              <ChevronUp size={16} />
              Show less
            </>
          ) : (
            <>
              <ChevronDown size={16} />
              Read full passage
            </>
          )}
        </button>
      )}
    </div>
  )
}

function getTableRows(table) {
  const sourceRows = Array.isArray(table.table_data) ? table.table_data : []

  if (sourceRows.length === 0) {
    return { columns: [], rows: [] }
  }

  const declaredColumns =
    (Array.isArray(table.column_headers) && table.column_headers.length) ||
    Number(table.column_count) ||
    Number(table.validation_results?.column_count) ||
    Number(table.validation?.column_count) ||
    0

  const isFlatData = !Array.isArray(sourceRows[0]) && (
    sourceRows[0] === null || typeof sourceRows[0] !== 'object'
  )

  let rows = sourceRows

  // Some API responses serialize normalized cells as one flat array.
  // Rebuild the original rows using the table's stored dimensions.
  if (isFlatData) {
    let width = Number(declaredColumns) || 0

    if (!width && Number(table.row_count) > 0 &&
        sourceRows.length % Number(table.row_count) === 0) {
      width = sourceRows.length / Number(table.row_count)
    }

    if (!width) {
      // Fallback for flat arrays without dimensions: a header row is commonly
      // followed by the first numeric data cell. Use that boundary as width.
      const firstNumericIndex = sourceRows.findIndex((value, index) =>
        index > 1 && isNumericCell(value)
      )
      if (firstNumericIndex > 1) width = firstNumericIndex
    }

    if (!width || width < 1 || sourceRows.length % width !== 0) {
      width = 1
    }

    rows = []
    for (let index = 0; index < sourceRows.length; index += width) {
      rows.push(sourceRows.slice(index, index + width))
    }
  }

  // Normalize object-shaped rows.
  rows = rows.map((row) => {
    if (Array.isArray(row)) return row
    if (row && typeof row === 'object') return Object.values(row)
    return [row]
  })

  // Some PDFs use a two-column page layout. PyMuPDF can then return one
  // logical table spread across many mostly-empty columns. The state-wise
  // COVID table is recognizable by its four headers and state-name rows.
  // Compact only this clearly identifiable sparse layout; do not compact
  // ordinary tables, where empty cells may be meaningful.
  let normalizedDeclaredColumns = Number(declaredColumns) || 0
  const nonEmpty = (row) =>
    row.filter((cell) => cell !== null && cell !== undefined &&
      String(cell).trim() !== '')

  const rawHeaderCells = nonEmpty(rows[0] || []).map((cell) =>
    String(cell).trim()
  )
  const headerText = rawHeaderCells.join(' ').toLowerCase()
  const looksLikeStateCasesTable =
    rows.length >= 3 &&
    (rows[0]?.length || 0) >= 7 &&
    /state\s*name/.test(headerText) &&
    /confirmed/.test(headerText) &&
    /recovered/.test(headerText) &&
    /death/.test(headerText) &&
    rawHeaderCells.length === 4

  if (looksLikeStateCasesTable) {
    rows = rows.map((row, rowIndex) => {
      const cells = nonEmpty(row)

      // A stray single-character OCR fragment (for example "h") appears
      // in an otherwise numeric state row in this source PDF.
      if (rowIndex > 0) {
        return cells.filter((cell, index) => {
          const value = String(cell).trim()
          if (index > 0 && /^[A-Za-z]$/.test(value)) return false
          return true
        })
      }

      return cells
    })

    normalizedDeclaredColumns = 4
  }

  const width = Math.max(
    normalizedDeclaredColumns,
    ...rows.map((row) => row.length),
  )

  rows = rows.map((row) =>
    Array.from({ length: width }, (_, index) => row[index] ?? null)
  )

  const explicitHeaders = Array.isArray(table.column_headers)
    ? table.column_headers.map((header, index) => {
        if (typeof header === 'string') return header
        if (header && typeof header === 'object') {
          return String(
            header.name ?? header.label ?? header.title ?? `Column ${index + 1}`
          )
        }
        return `Column ${index + 1}`
      })
    : []

  const firstRow = rows[0] || []
  const followingRows = rows.slice(1)

  // When headers were stored as the first row of table_data, recognize them
  // only when subsequent rows contain numeric values in data columns.
  const firstRowLooksLikeHeader =
    !explicitHeaders.length &&
    firstRow.length > 1 &&
    firstRow.every((cell) => typeof cell === 'string' && cell.trim()) &&
    firstRow.some((cell) => /[a-z]/i.test(cell)) &&
    followingRows.some((row) =>
      row.slice(1).some((cell) =>
        cell != null && cell !== '' &&
        /^[-+]?[\d,.]+%?$/.test(String(cell).trim())
      )
    )

  const columns = explicitHeaders.length
    ? Array.from({ length: width }, (_, index) =>
        explicitHeaders[index] || `Column ${index + 1}`
      )
    : firstRowLooksLikeHeader
      ? firstRow.map((cell, index) => String(cell || `Column ${index + 1}`))
      : Array.from({ length: width }, (_, index) => `Column ${index + 1}`)

  if (firstRowLooksLikeHeader) {
    rows = followingRows

    // PyMuPDF can split a multi-line header across two columns while merging
    // the corresponding two data values into the first cell. For example:
    // headers: ["Total confirmed (increa cases", "sedno)"]
    // row:     ["3588 2601,,", ""]
    // should become headers ["Total confirmed cases", "(increased no)"]
    // and cells ["3588", "2601"].
    const splitHeaderPairs = []

    for (let index = 0; index < firstRow.length - 1; index += 1) {
      const currentHeader = String(firstRow[index] ?? '').toLowerCase()
      const nextHeader = String(firstRow[index + 1] ?? '').toLowerCase()
      const isSplitIncreaseHeader =
        /increa/.test(currentHeader) && /^\s*sed\s*no\b/.test(nextHeader)

      if (isSplitIncreaseHeader) {
        splitHeaderPairs.push(index)
      }
    }

    if (splitHeaderPairs.length > 0) {
      splitHeaderPairs.forEach((columnIndex) => {
        const baseHeader = String(columns[columnIndex] ?? '')
          .replace(/\s*\(?increa.*$/i, '')
          .trim()
        columns[columnIndex] = baseHeader || `Column ${columnIndex + 1}`
        columns[columnIndex + 1] = '(increased no)'
      })

      rows = rows.map((row) => {
        const repairedRow = [...row]

        splitHeaderPairs.forEach((columnIndex) => {
          const currentValue = repairedRow[columnIndex]
          const nextValue = repairedRow[columnIndex + 1]
          const nextCellIsEmpty =
            nextValue === null || nextValue === undefined || String(nextValue).trim() === ''

          if (!nextCellIsEmpty || currentValue === null || currentValue === undefined) {
            return
          }

          const valueText = String(currentValue).trim()
          // Match two distinct numeric values separated by whitespace. Commas
          // inside a number are allowed; trailing OCR punctuation is removed.
          const numericParts = valueText.match(/[-+]?\d[\d,]*(?:\.\d+)?%?/g) || []
          const remainder = valueText
            .replace(/[-+]?\d[\d,]*(?:\.\d+)?%?/g, '')
            .replace(/[\s,.;]/g, '')

          if (numericParts.length === 2 && remainder === '') {
            repairedRow[columnIndex] = numericParts[0].replace(/[,.;]+$/, '')
            repairedRow[columnIndex + 1] = numericParts[1].replace(/[,.;]+$/, '')
          }
        })

        return repairedRow
      })
    }
  }
  return { columns, rows }
}

function getCellValue(row, column, index) {
  let value

  if (Array.isArray(row)) {
    value = row[index]
  } else if (row && typeof row === 'object') {
    value = row[column]
  } else {
    value = row
  }

  if (value === null || value === undefined || value === '') return '—'

  if (typeof value === 'object') {
    return JSON.stringify(value)
  }

  // Format whole-number table cells with thousands separators without
  // changing percentages, decimals, dates, or other text values.
  if (typeof value === 'number' && Number.isSafeInteger(value)) {
    return new Intl.NumberFormat('en-US').format(value)
  }

  const text = String(value).trim()
  if (/^[-+]?\d[\d,]*[,.]?$/.test(text)) {
    // Remove OCR/extraction punctuation at the end (e.g. "2040,") and
    // normalize existing grouping before applying consistent formatting.
    const normalized = text.replace(/[,.]+$/, '').replace(/,/g, '')
    const numericValue = Number(normalized)

    if (Number.isSafeInteger(numericValue)) {
      return new Intl.NumberFormat('en-US').format(numericValue)
    }
  }

  return String(value)
}

function isNumericCell(value) {
  if (value === null || value === undefined || value === '') return false

  // PDF extraction can leave punctuation after numeric values, for example
  // "723%." or "577% -.". Ignore those trailing OCR marks when deciding
  // alignment, but keep the original displayed value unchanged.
  const normalized = String(value)
    .trim()
    .replace(/\s+/g, '')
    .replace(/[.,;:]+$/g, '')
    .replace(/-$/g, '')

  return /^[-+]?(?:\d[\d,]*(?:\.\d+)?|\.\d+)%?$/.test(normalized)
}
function TablePreview({ table, compact = false }) {
  const { columns, rows } = getTableRows(table)

  if (rows.length === 0) {
    return (
      <p className="py-4 text-sm text-slate-500">
        No normalized table rows are available.
      </p>
    )
  }

  const visibleRows = compact ? rows.slice(0, 5) : rows

  return (
    <div className="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
      <div className="overflow-x-auto">
        <table className="w-full min-w-[640px] border-collapse text-sm">
          <thead>
            <tr className="bg-slate-100">
              {columns.map((column, index) => (
                <th
                  key={`${column}-${index}`}
                  scope="col"
                  className={[
                    'border-b border-r border-slate-200 px-4 py-3.5',
                    'text-left text-xs font-semibold uppercase tracking-wide',
                    'text-slate-700 last:border-r-0',
                    index === 0 ? 'min-w-[180px]' : 'min-w-[130px]',
                  ].join(' ')}
                >
                  {column}
                </th>
              ))}
            </tr>
          </thead>

          <tbody>
            {visibleRows.map((row, rowIndex) => (
              <tr
                key={rowIndex}
                className={[
                  'transition-colors hover:bg-indigo-50/50',
                  rowIndex % 2 === 0 ? 'bg-white' : 'bg-slate-50/70',
                ].join(' ')}
              >
                {columns.map((column, columnIndex) => {
                  const value = row[columnIndex]
                  const displayValue = getCellValue(row, column, columnIndex)
                  const numeric = isNumericCell(value)

                  return (
                    <td
                      key={`${rowIndex}-${columnIndex}`}
                      className={[
                        'border-b border-r border-slate-100 px-4 py-3',
                        'text-slate-700 last:border-r-0 whitespace-nowrap',
                        columnIndex === 0
                          ? 'font-medium text-slate-800'
                          : 'tabular-nums',
                        numeric ? 'text-right' : 'text-left',
                      ].join(' ')}
                    >
                      {displayValue}
                    </td>
                  )
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {compact && rows.length > visibleRows.length && (
        <div className="border-t border-slate-200 bg-slate-50 px-4 py-2.5 text-xs text-slate-500">
          Showing {visibleRows.length} of {rows.length} rows. Expand to view the complete table.
        </div>
      )}
    </div>
  )
}

// Questions allowed in one chat. Keep in step with MAX_ENTRIES_PER_SESSION
// in backend/database/research_session_repository.py (the server enforces it).
const MAX_QUESTIONS_PER_CHAT = 10

let turnCounter = 0

// One question in the chat thread and the answer to it.
// status: loading | done | stopped | error
function makeTurn(fields) {
  turnCounter += 1
  return {
    key: `turn-${turnCounter}`,
    entryId: null,
    query: '',
    results: [],
    relevantTables: [],
    summaryPending: {},
    status: 'done',
    error: '',
    ...fields,
  }
}

function ResultsSkeleton({ label, steps }) {
  return (
    <div className="space-y-4" aria-busy="true" aria-label={label}>
      <AgentProgress steps={steps} />
      {[0, 1, 2].map((index) => (
        <div
          key={index}
          className="bg-white border border-slate-200 rounded-2xl shadow-sm p-5 animate-pulse"
        >
          <div className="flex items-start gap-4">
            <div className="h-10 w-10 rounded-xl bg-slate-200 shrink-0" />
            <div className="flex-1 space-y-3">
              <div className="h-4 rounded bg-slate-200 w-2/3" />
              <div className="h-3 rounded bg-slate-200 w-1/3" />
              <div className="h-3 rounded bg-slate-100 w-full" />
              <div className="h-3 rounded bg-slate-100 w-5/6" />
            </div>
          </div>
        </div>
      ))}
    </div>
  )
}

// One question and its results. Filter and sort are per question, so
// changing them on an earlier answer leaves the others alone.
function SearchTurn({ turn }) {
  const { query, results, relevantTables, summaryPending, status, error } = turn
  const [sourceFilter, setSourceFilter] = useState('all')
  const [sortBy, setSortBy] = useState('relevance')

  const queryTerms = useMemo(() => getQueryTerms(query), [query])

  const sourceCounts = useMemo(() => {
    const counts = new Map()
    results.forEach((paper) => {
      if (paper.source_name) counts.set(paper.source_name, (counts.get(paper.source_name) || 0) + 1)
    })
    return [...counts.entries()]
  }, [results])

  const rankedResults = useMemo(() => {
    const maxScore = Math.max(0, ...results.map((paper) => Number(paper.document_relevance_score) || 0))
    return results.map((paper, index) => ({
      paper,
      rank: index + 1,
      relevance: maxScore > 0 ? (Number(paper.document_relevance_score) || 0) / maxScore : undefined,
      time: new Date(paper.published_date).getTime(),
    }))
  }, [results])

  const visibleResults = useMemo(() => {
    const filtered = sourceFilter === 'all'
      ? rankedResults
      : rankedResults.filter((item) => item.paper.source_name === sourceFilter)
    if (sortBy === 'relevance') return filtered
    const direction = sortBy === 'newest' ? -1 : 1
    return [...filtered].sort((a, b) => {
      const aMissing = Number.isNaN(a.time)
      const bMissing = Number.isNaN(b.time)
      if (aMissing || bMissing) return aMissing - bMissing
      return (a.time - b.time) * direction
    })
  }, [rankedResults, sourceFilter, sortBy])

  const pendingSummaryCount = Object.keys(summaryPending).length
  const summarizedCount = results.length - pendingSummaryCount
  const hasResults = results.length > 0

  return (
    <article data-turn={turn.key} className="scroll-mt-6 space-y-6">
      <div className="flex justify-end">
        <div className="max-w-[85%] rounded-2xl rounded-br-md bg-indigo-600 px-4 py-2.5 text-[15px] leading-6 text-white shadow-sm">
          {query}
        </div>
      </div>

      {status === 'loading' && (
        <ResultsSkeleton
          label="Searching documents"
          steps={[
            { label: 'Searching & ranking library', state: 'active' },
            { label: 'Summarizing papers', state: 'pending' },
          ]}
        />
      )}

      {status === 'stopped' && (
        <div className="flex items-center gap-2 text-sm text-slate-500">
          <span className="h-2 w-2 rounded-[2px] bg-slate-400" aria-hidden="true" />
          Search stopped. Edit your question below or run it again.
        </div>
      )}

      {status === 'error' && (
        <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-600">
          {error}
        </div>
      )}

      {status === 'done' && hasResults && (
        <ErrorBoundary>
          <section className="space-y-4">
            <AgentProgress
              steps={[
                { label: `Found ${results.length} document${results.length !== 1 ? 's' : ''}`, state: 'done' },
                pendingSummaryCount > 0
                  ? { label: `Summarizing ${summarizedCount}/${results.length}`, state: 'active' }
                  : { label: 'Summaries complete', state: 'done' },
              ]}
            />

            <div className="border-b border-slate-200 pb-3">
              <div className="flex flex-wrap items-end justify-between gap-3">
                <div className="min-w-0">
                  <h2 className="text-lg font-semibold text-slate-900">Matching Documents</h2>
                  <p className="mt-0.5 truncate text-xs text-slate-500">
                    {sortBy === 'relevance' ? 'Ranked by relevance to' : 'Sorted by publication date for'}{' '}
                    <span className="font-medium text-slate-700">“{query}”</span>
                  </p>
                </div>
                <label className="flex items-center gap-2 text-xs font-medium text-slate-500">
                  <ArrowDownUp size={13} />
                  <select
                    value={sortBy}
                    onChange={(e) => setSortBy(e.target.value)}
                    className="rounded-lg border border-slate-200 bg-white py-1.5 pl-2 pr-7 text-xs font-medium text-slate-700 outline-none transition focus:border-indigo-400 focus:ring-2 focus:ring-indigo-100"
                  >
                    <option value="relevance">Most relevant</option>
                    <option value="newest">Newest first</option>
                    <option value="oldest">Oldest first</option>
                  </select>
                </label>
              </div>

              {sourceCounts.length > 1 && (
                <div className="mt-3 flex flex-wrap items-center gap-1.5" role="group" aria-label="Filter by source">
                  {[['all', results.length], ...sourceCounts].map(([source, count]) => {
                    const active = sourceFilter === source
                    return (
                      <button
                        key={source}
                        type="button"
                        aria-pressed={active}
                        onClick={() => setSourceFilter(source)}
                        className={`rounded-full border px-3 py-1 text-xs font-medium transition ${
                          active
                            ? 'border-indigo-600 bg-indigo-600 text-white shadow-sm'
                            : 'border-slate-200 bg-white text-slate-600 hover:border-indigo-200 hover:text-indigo-700'
                        }`}
                      >
                        {source === 'all' ? 'All sources' : source}
                        <span className={`ml-1.5 tabular-nums ${active ? 'text-indigo-200' : 'text-slate-400'}`}>{count}</span>
                      </button>
                    )
                  })}
                </div>
              )}
            </div>

            <div className="space-y-4">
              {visibleResults.map(({ paper, rank, relevance }, index) => (
                <div
                  key={paper.document_id}
                  className="animate-result-enter"
                  style={{ animationDelay: `${Math.min(index, 8) * 60}ms` }}
                >
                  <DocumentResultCard
                    paper={paper}
                    tables={relevantTables}
                    summaryLoading={Boolean(summaryPending[paper.document_id])}
                    rank={rank}
                    relevance={relevance}
                    terms={queryTerms}
                  />
                </div>
              ))}
            </div>
          </section>
        </ErrorBoundary>
      )}

      {status === 'done' && !hasResults && (
        <div className="rounded-2xl border border-dashed border-slate-200 bg-white p-10 text-center">
          <div className="mx-auto mb-3 flex h-11 w-11 items-center justify-center rounded-xl bg-slate-100 text-slate-400">
            <Search size={20} />
          </div>
          <p className="text-sm font-medium text-slate-700">No matching documents found</p>
          <p className="mt-1 text-xs text-slate-500">Try broader terms or a synonym in a follow-up question below.</p>
        </div>
      )}
    </article>
  )
}

export default function UserSearch({ sessionId = null, instanceKey = null }) {
  const [query, setQuery] = useState('')

  // The chat thread: one turn per question, oldest first.
  const [turns, setTurns] = useState([])
  const [loading, setLoading] = useState(false)
  // Set when the server says this chat already holds the maximum questions.
  const [chatFull, setChatFull] = useState(false)
  const [scrollTarget, setScrollTarget] = useState(null)

  const searchRunRef = useRef(0)
  const aliveRef = useRef(true)
  const formRef = useRef(null)
  const inputRef = useRef(null)
  const scrollRef = useRef(null)
  const contentRef = useRef(null)
  // Shows the jump-to-bottom button when the reader is far from the end.
  const [showJumpToBottom, setShowJumpToBottom] = useState(false)

  // Saved sessions (Recents). A session id in the URL means "open it";
  // activeSessionRef is the chat that follow-up questions are added to.
  const navigate = useNavigate()
  const { refreshRecents } = useOutletContext() || {}
  const [openingSession, setOpeningSession] = useState(Boolean(sessionId))
  const [openError, setOpenError] = useState('')
  const activeSessionRef = useRef(null)

  useEffect(() => {
    aliveRef.current = true
    return () => {
      aliveRef.current = false
    }
  }, [])

  const updateTurn = (key, change) => {
    setTurns((prev) => prev.map((turn) => (turn.key === key ? change(turn) : turn)))
  }

  // Fetch the summaries a turn is missing, three at a time, and store each
  // one in the saved entry as well (entryId). Keeps going while later
  // questions run; stops only when the page is left.
  const fetchSummariesProgressively = async (turn) => {
    const pendingDocs = turn.results.filter((doc) => doc?.document_id && !doc.summary)
    if (pendingDocs.length === 0) return

    updateTurn(turn.key, (current) => ({
      ...current,
      summaryPending: Object.fromEntries(pendingDocs.map((doc) => [doc.document_id, true])),
    }))

    let nextIndex = 0
    const worker = async () => {
      while (nextIndex < pendingDocs.length) {
        if (!aliveRef.current) return

        const docId = pendingDocs[nextIndex].document_id
        nextIndex += 1

        let summary = null
        try {
          summary = await getDocumentSummary(turn.query, docId, turn.entryId)
        } catch {
          // Leave the summary empty (card shows its fallback once the
          // skeleton clears); retrieval results are unaffected.
        }

        if (!aliveRef.current) return

        updateTurn(turn.key, (current) => {
          const nextPending = { ...current.summaryPending }
          delete nextPending[docId]
          return {
            ...current,
            summaryPending: nextPending,
            results: summary
              ? current.results.map((paper) =>
                  paper.document_id === docId ? { ...paper, summary } : paper
                )
              : current.results,
          }
        })
      }
    }

    await Promise.all(
      Array.from({ length: Math.min(3, pendingDocs.length) }, worker)
    )
  }

  // Open a saved session (mount with a session id in the URL). Every
  // question is shown exactly as saved; summaries that never finished are
  // fetched now (newest question first) and saved into the session too.
  useEffect(() => {
    if (!sessionId) return undefined
    let cancelled = false

    getActivity(sessionId)
      .then(async (session) => {
        if (cancelled) return
        const loaded = (session.entries || []).map((entry) => {
          const snapshot = entry.result_snapshot || {}
          return makeTurn({
            entryId: entry.id,
            query: entry.query,
            results: Array.isArray(snapshot.results) ? snapshot.results : [],
            relevantTables: snapshot.relevant_tables || [],
          })
        })
        activeSessionRef.current = session.id
        setTurns(loaded)
        setChatFull(loaded.length >= MAX_QUESTIONS_PER_CHAT)
        if (loaded.length) setScrollTarget({ key: loaded[loaded.length - 1].key, smooth: false })
        setOpeningSession(false)

        for (const turn of [...loaded].reverse()) {
          if (cancelled || !aliveRef.current) return
          await fetchSummariesProgressively(turn)
        }
      })
      .catch((err) => {
        if (cancelled) return
        setOpenError(err.message || 'Could not open this research session.')
        setOpeningSession(false)
      })

    return () => {
      cancelled = true
    }
    // Runs once per mounted session: SearchWorkspace remounts this page for
    // every different session, so later renders must not reload it.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [sessionId])

  const questionsUsed = turns.filter((turn) => turn.status !== 'error').length
  const atLimit = chatFull || questionsUsed >= MAX_QUESTIONS_PER_CHAT

  const handleSearch = async (e) => {
    e.preventDefault()

    const searchQueryText = query.trim()
    if (!searchQueryText || loading || atLimit) return

    const runId = searchRunRef.current + 1
    searchRunRef.current = runId

    const turn = makeTurn({ query: searchQueryText, status: 'loading' })
    setTurns((prev) => [...prev, turn])
    setScrollTarget({ key: turn.key, smooth: true })
    setQuery('')
    setLoading(true)

    try {
      // Fast first paint: retrieval results render promptly while
      // per-document summaries are fetched progressively afterwards.
      const data = await searchKnowledgeBase(searchQueryText, {
        includeSummaries: false,
        sessionId: activeSessionRef.current,
      })

      // The backend saved the question (even if Stop was pressed meanwhile).
      // A new chat moves to its URL without remounting (see SearchWorkspace).
      if (aliveRef.current && data.session_id) {
        if (data.session_id !== activeSessionRef.current) {
          activeSessionRef.current = data.session_id
          navigate(`/research/${data.session_id}`, {
            replace: true,
            state: { searchInstanceKey: instanceKey },
          })
        }
        refreshRecents?.()
      }

      if (searchRunRef.current !== runId) return

      const answered = {
        ...turn,
        status: 'done',
        entryId: data.entry_id || null,
        results: data.results || [],
        relevantTables: data.relevant_tables || [],
      }
      updateTurn(turn.key, () => answered)
      setLoading(false)

      void fetchSummariesProgressively(answered).then(() => {
        // A new chat's model-written title is ready by now; pick it up.
        if (data.entry_count === 1 && aliveRef.current) refreshRecents?.()
      })
    } catch (err) {
      if (err.code === 'session_full') setChatFull(true)
      if (searchRunRef.current === runId) {
        updateTurn(turn.key, (current) => ({
          ...current,
          status: 'error',
          error: err.message || 'Something went wrong.',
        }))
      }
    } finally {
      if (searchRunRef.current === runId) {
        setLoading(false)
      }
    }
  }

  // Example prompts reuse the existing submit path: the query is committed
  // synchronously, then the form is submitted so handleSearch runs unchanged.
  const runExamplePrompt = (prompt) => {
    if (loading) return
    flushSync(() => setQuery(prompt))
    formRef.current?.requestSubmit()
  }

  // Stop an in-flight search. Bumping the run id makes handleSearch ignore
  // the response when it arrives; the question goes back into the input.
  const stopSearch = () => {
    searchRunRef.current += 1
    setLoading(false)
    const pending = turns.find((turn) => turn.status === 'loading')
    setTurns((prev) =>
      prev.map((turn) => (turn.status === 'loading' ? { ...turn, status: 'stopped' } : turn))
    )
    if (pending && !query.trim()) setQuery(pending.query)
    requestAnimationFrame(() => inputRef.current?.focus())
  }

  // "/" or Ctrl/Cmd+K focuses the query bar from anywhere on the page.
  useEffect(() => {
    function handleKeyDown(event) {
      const target = event.target
      const isTyping =
        target instanceof HTMLElement &&
        (target.isContentEditable || ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName))
      const isShortcut =
        ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') ||
        (event.key === '/' && !isTyping)
      if (!isShortcut) return
      event.preventDefault()
      inputRef.current?.focus()
      inputRef.current?.select()
    }
    window.addEventListener('keydown', handleKeyDown)
    return () => window.removeEventListener('keydown', handleKeyDown)
  }, [])

  // Bring a newly asked question (or the latest one of an opened chat) to
  // the top of the conversation area.
  useEffect(() => {
    if (!scrollTarget) return
    const element = scrollRef.current?.querySelector(`[data-turn="${scrollTarget.key}"]`)
    element?.scrollIntoView({ block: 'start', behavior: scrollTarget.smooth ? 'smooth' : 'auto' })
  }, [scrollTarget])

  const isCompact = turns.length > 0 || openingSession || Boolean(openError)

  // Track the distance to the end of the conversation: on scroll, and when
  // the content grows or shrinks (results, summaries or expanded cards).
  useEffect(() => {
    const scroller = scrollRef.current
    const content = contentRef.current
    if (!scroller || !content) return undefined

    const update = () => {
      const distance = scroller.scrollHeight - scroller.scrollTop - scroller.clientHeight
      setShowJumpToBottom(distance > 240)
    }

    scroller.addEventListener('scroll', update, { passive: true })
    const observer = new ResizeObserver(update)
    observer.observe(content)
    observer.observe(scroller)
    return () => {
      scroller.removeEventListener('scroll', update)
      observer.disconnect()
    }
  }, [])

  const jumpToBottom = () => {
    const scroller = scrollRef.current
    if (!scroller) return
    const reduceMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    scroller.scrollTo({ top: scroller.scrollHeight, behavior: reduceMotion ? 'auto' : 'smooth' })
  }

  // Search composer: rendered in the scroll area on the landing view and
  // docked below the scroll area (outside it) once a search has run.
  const composer = atLimit && isCompact ? (
    <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-amber-200 bg-amber-50 px-5 py-4">
      <p className="text-sm text-amber-800">
        This chat has reached its limit of {MAX_QUESTIONS_PER_CHAT} questions. Start a new chat to keep researching.
      </p>
      <button
        type="button"
        onClick={() => navigate('/')}
        className="inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700"
      >
        <Plus size={16} />
        New chat
      </button>
    </div>
  ) : (
      <form
        ref={formRef}
        onSubmit={handleSearch}
        className={isCompact ? '' : 'mx-auto w-full max-w-3xl'}
      >
        <div className="flex w-full min-w-0 items-center gap-2 rounded-2xl border border-slate-200 bg-white p-2 shadow-[0_1px_2px_rgba(15,23,42,0.04),0_8px_24px_-12px_rgba(15,23,42,0.12)] transition focus-within:border-indigo-400 focus-within:shadow-[0_0_0_4px_rgba(99,102,241,0.12),0_12px_32px_-12px_rgba(79,70,229,0.25)]">
          <Sparkles className="ml-3 shrink-0 text-indigo-500" size={20} aria-hidden="true" />

          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => { if (e.key === 'Escape') e.currentTarget.blur() }}
            placeholder={isCompact ? 'Ask a follow-up research question...' : 'Ask a research question, topic or concept...'}
            aria-label="Research query"
            className="min-w-0 flex-1 bg-transparent py-3 text-[15px] text-slate-800 outline-none placeholder:text-slate-400"
          />

          {!query && (
            <kbd className="hidden shrink-0 rounded-md border border-slate-200 bg-slate-50 px-1.5 py-0.5 font-sans text-[11px] font-medium text-slate-400 sm:inline">
              Ctrl K
            </kbd>
          )}

          {loading ? (
            <button
              type="button"
              onClick={stopSearch}
              aria-label="Stop searching"
              title="Stop searching"
              className="flex shrink-0 items-center gap-2.5 rounded-xl bg-slate-900 px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-slate-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-slate-500"
            >
              <span className="relative flex h-[18px] w-[18px] items-center justify-center" aria-hidden="true">
                <span className="absolute inset-0 animate-spin rounded-full border-2 border-white/25 border-t-white" />
                <span className="h-[7px] w-[7px] rounded-[2px] bg-white" />
              </span>
              <span className="hidden sm:inline">Stop</span>
            </button>
          ) : (
            <button
              type="submit"
              disabled={!query.trim()}
              aria-label="Run research query"
              className="flex shrink-0 items-center gap-2 rounded-xl bg-indigo-600 px-5 py-3 text-sm font-semibold text-white shadow-sm transition hover:bg-indigo-700 active:scale-[0.97] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-500 disabled:cursor-not-allowed disabled:bg-slate-200 disabled:text-slate-400 disabled:shadow-none"
            >
              <ArrowUp size={17} />
              <span className="hidden sm:inline">Research</span>
            </button>
          )}
        </div>
        {isCompact && (
          <p className="mt-2 text-center text-[11px] text-slate-400">
            Follow-up questions stay in this chat
            {questionsUsed > 0 && (
              <span className="tabular-nums"> · {questionsUsed} of {MAX_QUESTIONS_PER_CHAT} questions</span>
            )}
            . Answers come from your indexed research library.
          </p>
        )}

        {!isCompact && (
          <div className="mt-5 space-y-3">
            {/* Example prompts */}
            <div className="flex flex-wrap items-center justify-center gap-2">
              <span className="mr-1 text-xs font-medium text-slate-400">Try</span>
              {EXAMPLE_PROMPTS.map((prompt) => (
                <button
                  key={prompt}
                  type="button"
                  disabled={loading}
                  onClick={() => runExamplePrompt(prompt)}
                  className="rounded-full border border-slate-200 bg-white px-3.5 py-1.5 text-xs font-medium text-slate-600 transition hover:-translate-y-px hover:border-indigo-200 hover:bg-indigo-50 hover:text-indigo-700 disabled:cursor-not-allowed disabled:opacity-50"
                >
                  {prompt}
                </button>
              ))}
            </div>
          </div>
        )}
      </form>
  )

  return (
    <div className="flex h-full flex-col">
      <div className="relative min-h-0 flex-1">
      <div ref={scrollRef} className="h-full overflow-y-auto overscroll-contain px-4 sm:px-6 lg:px-8">
      <div ref={contentRef} className={`mx-auto max-w-5xl ${isCompact ? "pt-6 pb-8" : "pb-12"}`}>
      {/* Agent hero (landing view only) */}
      {!isCompact && (
        <div className="pt-14 pb-8 text-center sm:pt-20">
          <h1 className="text-3xl font-bold tracking-tight text-slate-900 sm:text-4xl">
            What would you like to research?
          </h1>
          <p className="mx-auto mt-3 max-w-2xl text-[15px] leading-7 text-slate-500">
            Discover literature, surface key passages and tables, and synthesize findings
            across your indexed research library.
          </p>
        </div>
      )}

      {/* Conversation thread: every question and its results, oldest first */}
      {isCompact && (
        <div className="space-y-12">
          {openingSession && (
            <ResultsSkeleton
              label="Opening saved research"
              steps={[{ label: 'Opening saved research', state: 'active' }]}
            />
          )}

          {openError && (
            <div className="rounded-xl border border-red-200 bg-red-50 p-4 text-sm text-red-600">
              {openError}
            </div>
          )}

          {turns.map((turn, index) => (
            <div key={turn.key} className={index > 0 ? 'border-t border-slate-200 pt-10' : undefined}>
              <SearchTurn turn={turn} />
            </div>
          ))}
        </div>
      )}

      {!isCompact && composer}

      {/* Initial state: what the agent can do */}
      {!isCompact && (
        <div className="mx-auto mt-10 grid w-full max-w-3xl gap-3 sm:grid-cols-3">
          {[
            { Icon: Search, title: 'Discover', text: 'Find the most relevant papers and passages in your library.' },
            { Icon: Table2, title: 'Extract', text: 'Surface data tables and key evidence from each document.' },
            { Icon: Layers, title: 'Synthesize', text: 'Summarize findings per paper to build your literature review.' },
          ].map(({ Icon, title, text }) => (
            <div key={title} className="rounded-2xl border border-slate-200 bg-white/70 p-4">
              <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-indigo-50 text-indigo-600">
                <Icon size={16} />
              </div>
              <p className="mt-3 text-sm font-semibold text-slate-800">{title}</p>
              <p className="mt-1 text-xs leading-5 text-slate-500">{text}</p>
            </div>
          ))}
        </div>
      )}
      </div>
      </div>
      {isCompact && (
        <div aria-hidden="true" className="pointer-events-none absolute inset-x-0 bottom-0 h-8 bg-gradient-to-t from-slate-50 to-slate-50/0" />
      )}
      {isCompact && (
        <button
          type="button"
          onClick={jumpToBottom}
          aria-label="Scroll to bottom"
          title="Scroll to bottom"
          tabIndex={showJumpToBottom ? 0 : -1}
          aria-hidden={!showJumpToBottom}
          className={`absolute bottom-4 left-1/2 z-10 flex h-10 w-10 -translate-x-1/2 items-center justify-center rounded-full border border-slate-200 bg-white text-slate-600 shadow-[0_4px_16px_-4px_rgba(15,23,42,0.25)] transition duration-200 hover:border-indigo-200 hover:bg-indigo-50 hover:text-indigo-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-indigo-500 ${
            showJumpToBottom ? 'translate-y-0 opacity-100' : 'pointer-events-none translate-y-2 opacity-0'
          }`}
        >
          <ArrowDown size={18} />
        </button>
      )}
      </div>

      {/* Docked composer: sits below the scroll area, so results never show beneath it */}
      {isCompact && (
        <div className="shrink-0 bg-slate-50 px-4 pt-2 pb-3 sm:px-6 sm:pb-4 lg:px-8">
          <div className="mx-auto max-w-5xl">{composer}</div>
        </div>
      )}
    </div>
  )
}
