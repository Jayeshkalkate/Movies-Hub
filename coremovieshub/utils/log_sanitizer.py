"""Sanitize external-service exception text before logging or persisting it."""

from __future__ import annotations

import re

_PATTERNS = (
    # Telegram bot token embedded in an API URL.
    (re.compile(r"(?i)\bbot\d+:[A-Za-z0-9_-]+"), "bot[REDACTED]"),
    # Query-string, JSON and key/value credential forms.
    (
        re.compile(
            r"(?i)(api[_-]?key|access[_-]?token|token|secret|password|authorization)"
            r"(\s*[=:]\s*)(?:bearer\s+)?(?:[\"']?)[^&\s,;\"']+"
        ),
        r"\1\2[REDACTED]",
    ),
    # HTTP Basic/Bearer credentials that may appear in a URL or exception.
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=-]+"), "Bearer [REDACTED]"),
    (re.compile(r"(?i)://[^:/\s]+:[^@/\s]+@"), "://[REDACTED]@"),
)


def sanitize_external_error(value: object, limit: int = 2000) -> str:
    """Return bounded diagnostic text with common credential patterns masked."""
    text = str(value or "External operation failed")
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text[: max(1, int(limit))]
