import { useState } from 'react'
import {
  Search,
  FileText,
  ChevronDown,
  ChevronUp,
  Loader2,
  Database,
  ExternalLink,
} from 'lucide-react'
import { searchKnowledgeBase } from '../services/searchService'
import { getTableDetails } from '../services/tableDetailsService'

function formatScore(score) {
  if (typeof score !== 'number') return 'N/A'
  return `${(score * 100).toFixed(1)}%`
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

export default function UserSearch() {
  const [query, setQuery] = useState('')

  const [results, setResults] = useState([])
  const [totalResults, setTotalResults] = useState(0)

  const [relevantTables, setRelevantTables] = useState([])

  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const [hasSearched, setHasSearched] = useState(false)

  const [expandedPapers, setExpandedPapers] = useState({})
  const [expandedTables, setExpandedTables] = useState({})
  const [tableDetails, setTableDetails] = useState({})
  const [tableDetailsLoading, setTableDetailsLoading] = useState({})
  const [tableDetailsErrors, setTableDetailsErrors] = useState({})
  const [expandedPassages, setExpandedPassages] = useState({})

  const handleSearch = async (e) => {
    e.preventDefault()

    if (!query.trim()) return

    setLoading(true)
    setError('')
    setHasSearched(false)

    setResults([])
    setTotalResults(0)

    setRelevantTables([])

    setExpandedPapers({})
    setExpandedTables({})
    setTableDetails({})
    setTableDetailsLoading({})
    setTableDetailsErrors({})
    setExpandedPassages({})

    try {
      const data = await searchKnowledgeBase(query.trim())

      setResults(data.results || [])
      setTotalResults(data.total_results || 0)

      setRelevantTables(data.relevant_tables || [])

      setHasSearched(true)
    } catch (err) {
      setError(err.message || 'Something went wrong.')
    } finally {
      setLoading(false)
    }
  }

  const togglePaper = (documentId) => {
    setExpandedPapers((prev) => ({
      ...prev,
      [documentId]: !prev[documentId],
    }))
  }

  const loadTableDetails = async (tableId) => {
    if (tableDetails[tableId] || tableDetailsLoading[tableId]) return

    setTableDetailsLoading((prev) => ({
      ...prev,
      [tableId]: true,
    }))
    setTableDetailsErrors((prev) => ({
      ...prev,
      [tableId]: '',
    }))

    try {
      const details = await getTableDetails(tableId)
      setTableDetails((prev) => ({
        ...prev,
        [tableId]: details,
      }))
    } catch (err) {
      setTableDetailsErrors((prev) => ({
        ...prev,
        [tableId]: err.message || 'Unable to load table details.',
      }))
    } finally {
      setTableDetailsLoading((prev) => ({
        ...prev,
        [tableId]: false,
      }))
    }
  }

  const toggleTable = (tableId) => {
    const willExpand = !expandedTables[tableId]

    setExpandedTables((prev) => ({
      ...prev,
      [tableId]: willExpand,
    }))

    if (willExpand) {
      loadTableDetails(tableId)
    }
  }

  const togglePassage = (passageKey) => {
    setExpandedPassages((prev) => ({
      ...prev,
      [passageKey]: !prev[passageKey],
    }))
  }

  return (
    <div className="max-w-5xl mx-auto">
      {/* Page heading */}
      <div className="mb-8">
        <h1 className="text-3xl font-bold tracking-tight text-slate-900">
          Knowledge Base Search
        </h1>
        <p className="mt-2 text-slate-500">
          Discover relevant information from your indexed research documents.
        </p>
      </div>

      {/* Search form */}
      <form onSubmit={handleSearch}>
        <div className="flex items-center gap-3 bg-white border border-slate-200 rounded-2xl p-2 shadow-sm focus-within:ring-2 focus-within:ring-indigo-100 focus-within:border-indigo-400 transition">
          <Search className="ml-3 text-slate-400 shrink-0" size={20} />

          <input
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Ask a question about your research documents..."
            className="flex-1 outline-none bg-transparent py-3 text-sm text-slate-700 placeholder:text-slate-400"
          />

          <button
            type="submit"
            disabled={loading || !query.trim()}
            className="bg-indigo-600 hover:bg-indigo-700 disabled:opacity-50 disabled:cursor-not-allowed text-white px-5 py-3 rounded-xl text-sm font-medium flex items-center gap-2 transition"
          >
            {loading ? (
              <Loader2 size={17} className="animate-spin" />
            ) : (
              <Search size={17} />
            )}
            Search
          </button>
        </div>
      </form>

      {/* Search info */}
      <div className="flex items-center justify-between mt-4 mb-8">
        <p className="text-xs text-slate-400">
          Semantic search across your locally indexed documents and tables
        </p>

        <span className="text-xs bg-indigo-50 text-indigo-700 px-3 py-1 rounded-full">
          Knowledge Base
        </span>
      </div>

      {/* Error */}
      {error && (
        <div className="mb-6 p-4 rounded-xl border border-red-200 bg-red-50 text-red-600 text-sm">
          {error}
        </div>
      )}

      {/* Loading */}
      {loading && (
        <div className="py-20 flex flex-col items-center text-slate-500">
          <Loader2 size={32} className="animate-spin text-indigo-600 mb-4" />
          <p className="text-sm">Searching documents and tables...</p>
        </div>
      )}

      {!loading && hasSearched && (
        <div className="space-y-10">

          {/* Document results with their relevant tables displayed inline */}
      <section>
        <div className="mb-5">
          <h2 className="text-lg font-semibold text-slate-800">
            Relevant Research Documents
          </h2>
          <p className="text-sm text-slate-500 mt-1">
            {totalResults} relevant {totalResults === 1 ? 'paper' : 'papers'} found
          </p>
        </div>

        {results.length > 0 ? (
          <div className="space-y-5">
            {results.map((paper) => {
              const isExpanded = expandedPapers[paper.document_id]
              const paperTables = relevantTables.filter(
                (table) => table.document_id === paper.document_id
              )
              // Keep passage text exactly as returned from the original PDF.
              // Tables are rendered separately below; do not edit passage evidence.
              const passages = (paper.relevant_passages || []).filter((passage) => {
                const hasBlocks = Array.isArray(passage.blocks) &&
                  passage.blocks.some((block) =>
                    block && typeof block.text === 'string' && block.text.trim()
                  )

                // New compact responses use structured blocks. Keep content as a
                // fallback for legacy passages that do not have structured blocks.
                return hasBlocks || (
                  typeof passage.content === 'string' && passage.content.length > 0
                )
              })

              const passageCount = passages.length

              return (
                <div
                  key={paper.document_id}
                  className="bg-white border border-slate-200 rounded-2xl shadow-sm overflow-hidden"
                >
                  {/* Paper header */}
                  <div className="p-6">
                    <div className="flex items-start gap-4">
                      <div className="h-11 w-11 rounded-xl bg-indigo-50 text-indigo-600 flex items-center justify-center shrink-0">
                        <FileText size={21} />
                      </div>

                      <div className="flex-1 min-w-0">
                        <h3 className="text-lg font-semibold text-slate-900 leading-snug">
                          {paper.title || 'Untitled Document'}
                        </h3>

                        <div className="flex flex-wrap items-center gap-3 mt-3">
                          <span className="text-xs text-slate-500">
                            {paper.source_name || 'Local Document'}
                          </span>

                          <span className="text-xs bg-emerald-50 text-emerald-700 px-2.5 py-1 rounded-full font-medium">
                            Relevance {formatScore(paper.similarity_score)}
                          </span>

                          <span className="text-xs text-slate-400">
                            {paper.retrieved_chunk_count} retrieved chunks
                          </span>

                          {paperTables.length > 0 && (
                            <span className="text-xs bg-purple-50 text-purple-700 px-2.5 py-1 rounded-full font-medium">
                              {paperTables.length} relevant {paperTables.length === 1 ? 'table' : 'tables'}
                            </span>
                          )}
                        </div>
                      </div>

                      {paper.pdf_url && (
                        <a
                          href={paper.pdf_url}
                          target="_blank"
                          rel="noopener noreferrer"
                          className="inline-flex items-center gap-2 shrink-0 text-sm font-medium text-indigo-600 hover:text-indigo-800 transition"
                          aria-label={`Open PDF for ${paper.title || 'research paper'}`}
                        >
                          <ExternalLink size={16} />
                          Open PDF
                        </a>
                      )}
                    </div>

                    {/* Expand button */}
                    <button
                      type="button"
                      onClick={() => togglePaper(paper.document_id)}
                      className="mt-5 flex items-center gap-2 text-sm font-medium text-indigo-600 hover:text-indigo-800 transition"
                    >
                      {isExpanded ? (
                        <>
                          <ChevronUp size={17} />
                          Hide relevant content
                        </>
                      ) : (
                        <>
                          <ChevronDown size={17} />
                          View relevant content ({passageCount} passages, {paperTables.length} tables)
                        </>
                      )}
                    </button>
                  </div>

                  {/* Relevant passages and tables for this paper */}
                  {isExpanded && (
                    <div className="border-t border-slate-100 bg-slate-50 p-5 space-y-6">
                      {/* Show explanatory passages first, then their structured tables. */}
                      <section className="space-y-4">
                        {(() => {
                          return (
                            <>
                              {passages.length > 0 && (
                                <div className="space-y-3">
                                  <h4 className="text-sm font-semibold text-slate-800">
                                    Relevant passages
                                  </h4>

                                  {passages.map((passage, index) => (
                                    <article
                                      key={`passage-${passage.chunk_id || index}`}
                                      className="bg-white border border-slate-200 rounded-xl p-6 shadow-sm"
                                    >
                                      <div className="flex flex-wrap items-center gap-2 mb-3">
                                        <span className="text-xs font-semibold text-indigo-700 bg-indigo-50 px-2.5 py-1 rounded-md">
                                          {passage.section_title || 'Section'}
                                        </span>

                                        {passage.parent_section_title && (
                                          <span className="text-xs text-slate-500">
                                            {passage.parent_section_title}
                                          </span>
                                        )}

                                        {passage.page_start != null && (
                                          <span className="text-xs text-slate-400">
                                            Page {passage.page_start}
                                            {passage.page_end !== passage.page_start
                                              ? `–${passage.page_end}`
                                              : ''}
                                          </span>
                                        )}

                                        {passage.source_precision && (
                                          <span
                                            className={`text-xs px-2 py-1 rounded-md font-medium ${
                                              passage.source_precision === 'exact'
                                                ? 'bg-emerald-50 text-emerald-700'
                                                : 'bg-amber-50 text-amber-700'
                                            }`}
                                            title={
                                              passage.source_precision === 'exact'
                                                ? 'Text is sliced using recorded source offsets.'
                                                : 'Legacy page-level fallback; exact character offsets are unavailable.'
                                            }
                                          >
                                            {passage.source_precision === 'exact'
                                              ? 'Exact source range'
                                              : 'Page-level source'}
                                          </span>
                                        )}

                                        <span className="text-xs text-emerald-700 ml-auto">
                                          {formatScore(passage.similarity_score)}
                                        </span>
                                      </div>

                                      <div className="rounded-lg bg-white">
                                        <PassageDisplay
                                          passage={passage}
                                          expanded={Boolean(expandedPassages[`${paper.document_id}-${passage.chunk_id || index}`])}
                                          onToggle={() => togglePassage(`${paper.document_id}-${passage.chunk_id || index}`)}
                                        />
                                      </div>

                                      {Array.isArray(passage.source_spans) &&
                                        passage.source_spans.length > 0 && (
                                          <details className="mt-3 border-t border-slate-100 pt-3">
                                            <summary className="cursor-pointer text-xs font-medium text-slate-500 hover:text-slate-700">
                                              View source-location details ({passage.source_spans.length} {passage.source_spans.length === 1 ? 'span' : 'spans'})
                                            </summary>
                                            <div className="mt-2 space-y-2">
                                              {passage.source_spans.map((span, spanIndex) => (
                                                <div
                                                  key={`${span.page_number}-${span.page_text_start}-${spanIndex}`}
                                                  className="rounded-lg bg-slate-50 border border-slate-100 px-3 py-2 text-xs text-slate-600"
                                                >
                                                  <div className="font-medium text-slate-700">
                                                    Page {span.page_number}
                                                  </div>
                                                  <div className="mt-1">
                                                    Character range: {span.page_text_start}–{span.page_text_end}
                                                  </div>
                                                  {span.block_number != null && (
                                                    <div>Block: {span.block_number}</div>
                                                  )}
                                                  {span.line_number != null && (
                                                    <div>Line: {span.line_number}</div>
                                                  )}
                                                  {span.coordinates != null && (
                                                    <div>Page coordinates: {JSON.stringify(span.coordinates)}</div>
                                                  )}
                                                </div>
                                              ))}
                                            </div>
                                          </details>
                                        )}
                                    </article>
                                  ))}
                                </div>
                              )}

                              {paperTables.length > 0 && (
                                <div className="space-y-3">
                                  <h4 className="text-sm font-semibold text-slate-800">
                                    Relevant tables
                                  </h4>

                                  {paperTables.map((table) => {
                                    const tableId = table.table_id
                                    const isTableExpanded = expandedTables[tableId]

                                    return (
                                      <article
                                        key={`table-${tableId}`}
                                        className="bg-white border border-slate-200 rounded-xl overflow-hidden"
                                      >
                                        <div className="p-5">
                                          <div className="min-w-0">
                                            <h5 className="font-semibold text-slate-900 leading-snug">
                                              {table.table_title ||
                                                (table.table_number
                                                  ? `Table ${table.table_number}`
                                                  : `Table ${table.table_index}`)}
                                            </h5>

                                            <div className="flex flex-wrap items-center gap-2 mt-2">
                                              {table.page_start != null && (
                                                <span className="text-xs text-slate-500">
                                                  Page {table.page_start}
                                                  {table.page_end !== table.page_start
                                                    ? `–${table.page_end}`
                                                    : ''}
                                                </span>
                                              )}

                                              {table.section_title && (
                                                <span className="text-xs text-slate-500">
                                                  {table.section_title}
                                                </span>
                                              )}

                                              <span className="text-xs bg-purple-50 text-purple-700 px-2.5 py-1 rounded-full font-medium">
                                                Table relevance {formatScore(table.similarity_score)}
                                              </span>
                                            </div>
                                          </div>

                                          <div className="mt-4">
                                            <TablePreview table={table} />
                                          </div>

                                          <button
                                            type="button"
                                            onClick={() => toggleTable(tableId)}
                                            className="mt-4 flex items-center gap-2 text-sm font-medium text-purple-600 hover:text-purple-800 transition"
                                          >
                                            {isTableExpanded ? (
                                              <>
                                                <ChevronUp size={17} />
                                                Hide extraction details
                                              </>
                                            ) : (
                                              <>
                                                <ChevronDown size={17} />
                                                View extraction details
                                              </>
                                            )}
                                          </button>
                                        </div>

                                        {isTableExpanded && (
                                          <div className="border-t border-slate-100 bg-slate-50 p-5 space-y-4">
                                            {tableDetailsLoading[tableId] ? (
                                              <div className="flex items-center gap-2 text-sm text-slate-500">
                                                <Loader2 size={16} className="animate-spin" />
                                                Loading extraction details...
                                              </div>
                                            ) : tableDetailsErrors[tableId] ? (
                                              <div className="space-y-3">
                                                <p className="text-sm text-red-600">
                                                  {tableDetailsErrors[tableId]}
                                                </p>
                                                <button
                                                  type="button"
                                                  onClick={() => loadTableDetails(tableId)}
                                                  className="text-sm font-medium text-indigo-600 hover:text-indigo-800"
                                                >
                                                  Retry loading details
                                                </button>
                                              </div>
                                            ) : tableDetails[tableId] ? (
                                              <>
                                                {tableDetails[tableId].table_text && (
                                                  <div>
                                                    <h6 className="text-sm font-semibold text-slate-800 mb-2">
                                                      Searchable table text
                                                    </h6>
                                                    <p className="bg-white border border-slate-200 rounded-xl p-4 text-sm text-slate-600 whitespace-pre-wrap leading-6">
                                                      {tableDetails[tableId].table_text}
                                                    </p>
                                                  </div>
                                                )}

                                                <div>
                                                  <div className="flex items-center gap-2 mb-3">
                                                    <Database size={17} className="text-purple-600" />
                                                    <h6 className="text-sm font-semibold text-slate-800">
                                                      Raw extracted data
                                                    </h6>
                                                  </div>
                                                  {tableDetails[tableId].raw_table_data != null ? (
                                                    <pre className="bg-slate-900 text-slate-100 rounded-xl p-4 text-xs leading-6 overflow-x-auto max-h-96 overflow-y-auto">
                                                      {JSON.stringify(tableDetails[tableId].raw_table_data, null, 2)}
                                                    </pre>
                                                  ) : (
                                                    <p className="text-sm text-slate-500 bg-white border border-slate-200 rounded-xl p-4">
                                                      Original raw extraction data is not available for this table.
                                                    </p>
                                                  )}
                                                </div>

                                                {Array.isArray(tableDetails[tableId].footnotes) &&
                                                  tableDetails[tableId].footnotes.length > 0 && (
                                                    <div>
                                                      <h6 className="text-sm font-semibold text-slate-800 mb-2">
                                                        Footnotes
                                                      </h6>
                                                      <p className="bg-white border border-slate-200 rounded-xl p-4 text-xs text-slate-600 whitespace-pre-wrap">
                                                        {tableDetails[tableId].footnotes.map((note) =>
                                                          typeof note === 'object'
                                                            ? JSON.stringify(note)
                                                            : String(note)
                                                        ).join(' | ')}
                                                      </p>
                                                    </div>
                                                  )}

                                                {(tableDetails[tableId].page_fragments ||
                                                  tableDetails[tableId].coordinates) && (
                                                    <div>
                                                      <h6 className="text-sm font-semibold text-slate-800 mb-2">
                                                        Source location and layout
                                                      </h6>
                                                      <pre className="bg-white border border-slate-200 rounded-xl p-4 text-xs leading-5 overflow-x-auto max-h-72">
                                                        {JSON.stringify({
                                                          page_fragments: tableDetails[tableId].page_fragments,
                                                          coordinates: tableDetails[tableId].coordinates,
                                                        }, null, 2)}
                                                      </pre>
                                                    </div>
                                                  )}
                                              </>
                                            ) : null}
                                          </div>
                                        )}
                                      </article>
                                    )
                                  })}
                                </div>
                              )}
                            </>
                          )
                        })()}
                      </section>

                      {passageCount === 0 && paperTables.length > 0 && (
                        <p className="text-sm text-slate-500">
                          No separate explanatory passage was retrieved for this paper. The matching structured tables are shown below.
                        </p>
                      )}

                      {passageCount === 0 && paperTables.length === 0 && (
                        <p className="text-sm text-slate-500">
                          No relevant passages or tables are available for this paper.
                        </p>
                      )}
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        ) : (
          <div className="bg-white border border-slate-200 border-dashed rounded-xl p-8 text-center">
            <FileText size={28} className="mx-auto text-slate-400 mb-3" />
            <p className="text-sm font-medium text-slate-700">
              No matching research documents found.
            </p>
            <p className="text-xs text-slate-500 mt-1">
              Try another query to find relevant research passages and tables.
            </p>
          </div>
        )}
      </section>
        </div>
      )}

      {/* Initial empty state */}
      {!loading && !hasSearched && !error && (
        <div className="mt-12 bg-white border border-slate-200 border-dashed rounded-2xl p-12 text-center">
          <div className="h-14 w-14 bg-slate-100 rounded-2xl flex items-center justify-center mx-auto mb-4">
            <Search size={24} className="text-slate-400" />
          </div>

          <h3 className="text-lg font-semibold text-slate-800">
            Search your research knowledge base
          </h3>

          <p className="text-sm text-slate-500 mt-2 max-w-md mx-auto">
            Enter a question, concept or research topic to find relevant passages
            and tables from the documents stored in your knowledge base.
          </p>
        </div>
      )}
    </div>
  )
}
