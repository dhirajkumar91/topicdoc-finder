import API_BASE_URL from "./api"

export async function searchKnowledgeBase(query, options = {}) {
  const { includeSummaries = true } = options

  const response = await fetch(`${API_BASE_URL}/api/search/`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ query, include_summaries: includeSummaries }),
  })

  if (!response.ok) {
    throw new Error(`Search failed: ${response.status}`)
  }

  return response.json()
}

export async function getDocumentSummary(query, documentId) {
  if (!documentId) {
    throw new Error('A valid document ID is required.')
  }

  const response = await fetch(`${API_BASE_URL}/api/search/summary/`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
    },
    body: JSON.stringify({ query, document_id: documentId }),
  })

  if (!response.ok) {
    throw new Error(`Document summary failed: ${response.status}`)
  }

  return response.json()
}
