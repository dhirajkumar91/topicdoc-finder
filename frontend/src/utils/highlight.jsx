const STOP_WORDS = new Set([
  'the', 'and', 'for', 'with', 'from', 'into', 'about', 'what', 'which', 'how',
  'are', 'was', 'were', 'does', 'did', 'has', 'have', 'that', 'this', 'these',
  'those', 'their', 'its', 'can', 'not', 'but', 'any', 'all', 'via', 'using',
])

function escapeRegExp(value) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')
}

/** Meaningful words of a query, used to highlight matches in results. */
export function getQueryTerms(query) {
  const words = String(query || '')
    .toLowerCase()
    .split(/[^\p{L}\p{N}-]+/u)
    .map((word) => word.replace(/^-+|-+$/g, ''))
    .filter((word) => word.length >= 2 && !STOP_WORDS.has(word))
  return [...new Set(words)]
}

/** Returns text with whole-word-prefix matches of terms wrapped in <mark>. */
export function highlightText(text, terms) {
  const value = String(text ?? '')
  if (!value || !terms?.length) return value

  const pattern = new RegExp(
    `(?<![\\p{L}\\p{N}])(${terms.map(escapeRegExp).join('|')})`,
    'giu',
  )
  const parts = value.split(pattern)
  if (parts.length === 1) return value

  return parts.map((part, index) =>
    index % 2 === 1 ? (
      <mark
        key={index}
        className="rounded-[3px] bg-indigo-100/80 px-0.5 text-inherit [box-decoration-break:clone]"
      >
        {part}
      </mark>
    ) : (
      part
    ),
  )
}
