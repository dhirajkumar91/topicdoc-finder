"""
Gemini embeddings with batching and API-key fallback.

* Batching: up to MAX_TEXTS_PER_REQUEST texts go in one request. Each text is
  sent as its own Content, so every text still gets its own vector, identical
  to embedding it alone. The free tier limits requests per day, so batching
  also stretches the daily quota by the same factor.
* Fallback: every GEMINI_API_KEY* in .env is used (GEMINI_API_KEY,
  GEMINI_API_KEY2, GEMINI_API_KEY_3, GEMINI_API_KEYS=a,b,...). A key that hits
  a limit rests for as long as Google asks (a day for daily quotas, seconds
  for per-minute limits) and the request moves straight on to the next key.
  When every key is out, EmbeddingQuotaExhausted says when one comes back,
  instead of retrying for minutes.
"""

import threading
import time

from dotenv import load_dotenv
from google import genai
from google.genai import types

from key_pool import MASK, KeyPool, _status_code, env_keys, retry_after_seconds


load_dotenv()

MODEL_NAME = "gemini-embedding-2"
EMBEDDING_DIMENSION = 768

# Gemini accepts up to 100 texts per embedding request.
MAX_TEXTS_PER_REQUEST = 100
# Roughly 15k tokens per request, so one request stays within free-tier
# per-minute token limits.
MAX_CHARS_PER_REQUEST = 60_000
# Per-minute limits clear within a minute, so waiting for a key is worth it
# up to this long while processing documents. Daily limits are never waited on.
MAX_WAIT_FOR_KEY_SECONDS = 65
# A user's search should not hang: wait at most this long for a key.
MAX_WAIT_FOR_QUERY_KEY_SECONDS = 5

API_KEYS = env_keys("GEMINI_API_KEY")

if not API_KEYS:
    raise ValueError("GEMINI_API_KEY is missing from environment variables.")

KEY_POOL = KeyPool(API_KEYS, cooldown_seconds=15)

_clients = {}
_clients_lock = threading.Lock()


class EmbeddingQuotaExhausted(RuntimeError):
    """Every Gemini API key is rate-limited or out of quota for now."""

    def __init__(self, message, ready_in_seconds):
        super().__init__(message)
        self.ready_in_seconds = ready_in_seconds


def _client(key):
    with _clients_lock:
        if key not in _clients:
            _clients[key] = genai.Client(api_key=key)
        return _clients[key]


def _format_wait(seconds):
    if seconds == float("inf"):
        return "an unknown time"
    seconds = int(seconds)
    if seconds >= 3600:
        return f"about {round(seconds / 3600, 1)} h"
    if seconds >= 60:
        return f"about {round(seconds / 60)} min"
    return f"{seconds} s"


def _classify_error(error):
    """
    How to treat a failed request: ("bad_request", None) is a problem with the
    input itself (retrying with another key cannot help); otherwise
    (kind, seconds) tells how long that key should rest.
    """

    status = _status_code(error)
    text = str(error)

    if status == 429 or "RESOURCE_EXHAUSTED" in text:
        delay = retry_after_seconds(error)

        if "PerDay" in text:
            return "daily quota", delay or 3600.0

        return "rate limit", delay or 60.0

    if status in (401, 403):
        return "invalid or unauthorised key", 6 * 3600.0

    if status == 400:
        return "bad_request", None

    # 5xx, timeouts, network errors: brief rest, try another key.
    return "temporary error", 10.0


def _embed_contents(texts, max_wait_seconds=MAX_WAIT_FOR_KEY_SECONDS):
    """Embed already-formatted texts in one request, falling back across keys."""

    contents = [types.Content(parts=[types.Part(text=text)]) for text in texts]
    config = types.EmbedContentConfig(output_dimensionality=EMBEDDING_DIMENSION)

    last_error = None
    # Enough attempts to try every key, plus a retry after a short wait.
    max_attempts = 2 * len(API_KEYS) + 2

    for _ in range(max_attempts):
        ready_in = KEY_POOL.next_ready_in()

        if ready_in > 0:
            if ready_in > max_wait_seconds:
                raise EmbeddingQuotaExhausted(
                    f"All {len(API_KEYS)} Gemini API key(s) are rate-limited or "
                    f"out of quota; the next one is usable again in "
                    f"{_format_wait(ready_in)}.",
                    ready_in,
                ) from last_error

            time.sleep(ready_in)

        key = KEY_POOL.next()

        try:
            response = _client(key).models.embed_content(
                model=MODEL_NAME,
                contents=contents,
                config=config,
            )

        except Exception as error:
            kind, cooldown = _classify_error(error)

            if kind == "bad_request":
                raise

            KEY_POOL.mark_failed(key, cooldown=cooldown)
            print(
                f"Gemini key {MASK(key)}: {kind}; resting it for "
                f"{_format_wait(cooldown)} and trying the next key."
            )
            last_error = error
            continue

        vectors = [embedding.values for embedding in response.embeddings]

        if len(vectors) != len(texts):
            raise ValueError(
                f"Expected {len(texts)} embeddings, received {len(vectors)}."
            )

        for vector in vectors:
            if len(vector) != EMBEDDING_DIMENSION:
                raise ValueError(
                    f"Expected {EMBEDDING_DIMENSION} dimensions, "
                    f"received {len(vector)}."
                )

        return vectors

    raise RuntimeError(
        f"Embedding request failed after {max_attempts} attempts: {last_error}"
    ) from last_error


def embedding_unavailable_reason():
    """
    None if a key is usable now (or within the normal short wait), otherwise
    a message saying when embeddings can run again. Lets a batch stop before
    extracting PDFs it could not embed.
    """

    ready_in = KEY_POOL.next_ready_in()

    if ready_in <= MAX_WAIT_FOR_KEY_SECONDS:
        return None

    return (
        f"Paused: all {len(API_KEYS)} Gemini API key(s) are out of quota. "
        f"The next one is usable again in {_format_wait(ready_in)}; "
        f"the remaining documents stay pending."
    )


def _format_document_text(text, title=None):
    document_title = title.strip() if title and title.strip() else "none"
    return f"title: {document_title} | text: {text.strip()}"


def plan_requests(texts):
    """
    Group texts into requests: at most MAX_TEXTS_PER_REQUEST texts and
    MAX_CHARS_PER_REQUEST characters each. Returns lists of indexes.
    """

    groups = []
    current = []
    current_chars = 0

    for index, text in enumerate(texts):
        length = len(text)

        if current and (
            len(current) >= MAX_TEXTS_PER_REQUEST
            or current_chars + length > MAX_CHARS_PER_REQUEST
        ):
            groups.append(current)
            current = []
            current_chars = 0

        current.append(index)
        current_chars += length

    if current:
        groups.append(current)

    return groups


def generate_document_embeddings(items):
    """
    Embed research-paper texts in as few requests as possible.

    Args:
        items: list of (text, title) pairs; texts must not be empty.

    Returns:
        A list of 768-float vectors, in the same order as items.
    """

    texts = []

    for text, title in items:
        if not text or not text.strip():
            raise ValueError("Text cannot be empty.")
        texts.append(_format_document_text(text, title))

    vectors = [None] * len(texts)

    for group in plan_requests(texts):
        group_vectors = _embed_contents([texts[index] for index in group])

        for index, vector in zip(group, group_vectors):
            vectors[index] = vector

    return vectors


def generate_document_embedding(text, title=None):
    """
    Generate an embedding for a research-paper text chunk.

    Returns a list of 768 floating-point numbers.
    """

    return generate_document_embeddings([(text, title)])[0]


def warm_up_embedding_client():
    """Create the Gemini client for the first key (no network call)."""

    return _client(API_KEYS[0]) is not None


def generate_query_embedding(query):
    """
    Generate an embedding for a user's search query.
    """

    if not query or not query.strip():
        raise ValueError("Query cannot be empty.")

    formatted_query = (
        f"task: search result | query: {query.strip()}"
    )

    return _embed_contents(
        [formatted_query],
        max_wait_seconds=MAX_WAIT_FOR_QUERY_KEY_SECONDS,
    )[0]
