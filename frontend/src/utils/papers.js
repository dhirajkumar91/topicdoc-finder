// Shared helpers for paper metadata, used by the admin pages.

// The academic sources registered in the backend (metadata/sources/registry.py).
// Keys match the `sources` / `source_name` values the API returns.
export const SOURCES = [
  { key: "openalex", label: "OpenAlex" },
  { key: "crossref", label: "Crossref" },
  { key: "arxiv", label: "arXiv" },
  { key: "pubmed", label: "PubMed" },
  { key: "semantic_scholar", label: "Semantic Scholar" },
  { key: "core", label: "CORE" },
];

export const SOURCE_LABELS = {
  ...Object.fromEntries(SOURCES.map((s) => [s.key, s.label])),
  "manual-upload": "Manual upload",
};

// Human label for a source key: known sources get their proper name,
// hostnames (e.g. from manual uploads) are kept as-is, anything else is
// title-cased ("some_source" -> "Some Source").
export function sourceLabel(key) {
  if (!key) return "Unknown";
  const value = String(key).trim();
  const known = SOURCE_LABELS[value.toLowerCase()];
  if (known) return known;
  if (value.includes(".")) return value;
  return value.replace(/[_-]+/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

// A DOI as a link, whether it is stored bare ("10.1/x"), prefixed ("doi:10.1/x")
// or already as a URL.
export function doiHref(doi) {
  const value = String(doi).trim();
  return /^https?:\/\//i.test(value) ? value : `https://doi.org/${value.replace(/^doi:\s*/i, "")}`;
}

// The DOI without any resolver prefix, for display.
export function doiText(doi) {
  return String(doi).trim().replace(/^https?:\/\/(dx\.)?doi\.org\//i, "").replace(/^doi:\s*/i, "");
}
