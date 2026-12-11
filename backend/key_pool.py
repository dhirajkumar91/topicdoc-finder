"""Reusable API key / token pools with automatic rotation and cooldown."""

from __future__ import annotations

import os
import threading
import time
from typing import Iterable, List, Optional


def _mask(key: str) -> str:
    if not key:
        return "<empty>"
    if len(key) <= 8:
        return "*" * len(key)
    return key[:4] + "..." + key[-4:]


def collect_keys(*names: str, env_names: Iterable[str] = ()) -> List[str]:
    """Collect keys from individual env vars and comma-separated pools."""
    collected: List[str] = []
    seen = set()

    def _add(raw: Optional[str]):
        if not raw:
            return
        for part in str(raw).split(","):
            value = part.strip()
            if value and value not in seen:
                seen.add(value)
                collected.append(value)

    for name in list(names) + list(env_names):
        _add(os.getenv(name))

    # Support comma-separated aggregate variables.
    for agg in ("GROQ_API_KEYS", "GEMINI_API_KEYS", "HF_TOKENS", "HUGGINGFACE_TOKENS"):
        _add(os.getenv(agg))

    # Indexed variants are handled by callers via explicit names; also scan.
    return collected


def env_keys(prefix: str, max_index: int = 30) -> List[str]:
    """
    Every key stored under a prefix, in order and de-duplicated:
    PREFIX, PREFIX1..PREFIX<n>, PREFIX_1..PREFIX_<n> and the comma-separated
    PREFIXS (e.g. GEMINI_API_KEY, GEMINI_API_KEY2, GEMINI_API_KEY_3,
    GEMINI_API_KEYS). Adding a key to .env is all it takes to use it.
    """
    names = [prefix]
    for index in range(1, max_index + 1):
        names += [f"{prefix}{index}", f"{prefix}_{index}"]
    names.append(f"{prefix}S")

    collected: List[str] = []
    seen = set()
    for name in names:
        for part in str(os.getenv(name) or "").split(","):
            value = part.strip()
            if value and value not in seen:
                seen.add(value)
                collected.append(value)
    return collected


def retry_after_seconds(error) -> Optional[float]:
    """
    The wait the provider asked for, if the error says so: Google's
    "retryDelay': '46468s'" or a "retry in 12.5s" / "Retry-After: 30" hint.
    """
    import re
    text = str(error or "")
    match = (
        re.search(r"retryDelay['\"]?\s*[:=]\s*['\"]?(\d+(?:\.\d+)?)s", text)
        or re.search(r"retry in (\d+(?:\.\d+)?)\s*s", text, re.IGNORECASE)
        or re.search(r"retry-after['\"]?\s*[:=]\s*['\"]?(\d+(?:\.\d+)?)", text, re.IGNORECASE)
    )
    return float(match.group(1)) if match else None


class KeyPool:
    def __init__(self, keys: Iterable[str], cooldown_seconds: float = 60.0):
        self._keys = [k for k in keys if k]
        self._cooldown_seconds = cooldown_seconds
        self._lock = threading.Lock()
        self._cooled_until = {k: 0.0 for k in self._keys}
        self._index = 0

    def __bool__(self):
        return bool(self._keys)

    def __len__(self):
        return len(self._keys)

    def keys(self) -> List[str]:
        return list(self._keys)

    def available(self) -> List[str]:
        now = time.monotonic()
        with self._lock:
            return [k for k in self._keys if self._cooled_until.get(k, 0.0) <= now]

    def next(self) -> Optional[str]:
        now = time.monotonic()
        with self._lock:
            # Prefer cooled-ready keys in round-robin order.
            for _ in range(len(self._keys)):
                key = self._keys[self._index % len(self._keys)]
                self._index += 1
                if self._cooled_until.get(key, 0.0) <= now:
                    return key
            # All cooled; return the one with earliest expiry.
            if self._keys:
                return min(self._keys, key=lambda k: self._cooled_until.get(k, 0.0))
            return None

    def cooled_until(self, key: str) -> float:
        """Monotonic time at which the key may be used again (0 = now)."""
        with self._lock:
            return self._cooled_until.get(key, 0.0)

    def next_ready_in(self) -> float:
        """Seconds until any key is usable (0 if one is ready now)."""
        now = time.monotonic()
        with self._lock:
            if not self._keys:
                return float("inf")
            return max(0.0, min(self._cooled_until.get(k, 0.0) for k in self._keys) - now)

    def mark_failed(self, key: str, error: Exception = None, cooldown: float = None):
        if cooldown is not None:
            with self._lock:
                self._cooled_until[key] = time.monotonic() + max(0.0, cooldown)
            return
        status = _status_code(error) if error is not None else None
        cooldown = self._cooldown_seconds
        # Permanent-ish auth errors: long cooldown.
        if status in (401, 403):
            cooldown = max(cooldown, 300.0)
        # Rate limit / quota: moderate cooldown.
        if status in (429, 413):
            cooldown = max(cooldown, 30.0)
        # 5xx / network / timeout: short cooldown.
        if status is None or (isinstance(status, int) and status >= 500):
            cooldown = max(cooldown, 15.0)
        with self._lock:
            self._cooled_until[key] = time.monotonic() + cooldown

    def reset(self, key: str):
        with self._lock:
            self._cooled_until[key] = 0.0


def _status_code(error):
    for attr in ("status_code", "code"):
        val = getattr(error, attr, None)
        try:
            if val is not None:
                return int(val)
        except (TypeError, ValueError):
            pass
    import re
    m = re.search(r"\b(401|403|408|413|429|500|502|503|504)\b", str(error))
    return int(m.group(1)) if m else None
"""Mask helper exported for logging."""
MASK = _mask
