# coremovieshub/services/gemini_search.py
"""
Natural-language search using Google Gemini (AI Studio free tier).

Two entry points
----------------
1. parse_query_to_filters(query) ->
   Convert a free-form query ("90s sci-fi about time travel") into a
   structured dict of filters we can run against the ORM.

2. rank_titles_with_gemini(query, candidates) ->
   Given a small list of candidate titles+overviews, ask Gemini to
   return their ids ordered by relevance.

Both functions degrade gracefully to `None` if:
    * GEMINI_API_KEY is not set
    * google-generativeai is not installed
    * the model refuses or times out
so the site always keeps working without AI.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import re
from typing import Any, Dict, List, Optional

from django.conf import settings
from django.core.cache import cache

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------

_MODEL = None
_MODEL_NAME_IN_USE = None
# Google retires models regularly (gemini-2.0-flash now returns 404). Try the
# configured model first, then these fallbacks; override with GEMINI_MODEL.
_DEFAULT_MODEL_NAME = "gemini-flash-latest"
_FALLBACK_MODELS = ("gemini-2.5-flash", "gemini-3.8-flash", "gemini-2.5-flash-lite")
_DISABLED_CACHE_KEY = "gemini:disabled"
_DISABLED_TTL = 60 * 30                      # pause AI calls for 30 min after hard failure
_PARSE_CACHE_TTL = 60 * 30                   # 30 minutes
_RANK_CACHE_TTL = 60 * 15                    # 15 minutes
_GENERATION_TIMEOUT_S = 20                   # hard cap per call
_MAX_RANK_CANDIDATES = 30                    # keep prompt small


def _model_candidates() -> List[str]:
    configured = (
        getattr(settings, "GEMINI_MODEL", None)
        or os.getenv("GEMINI_MODEL")
        or ""
    ).strip()
    names: List[str] = []
    # A retired default left in the environment must not keep breaking search.
    for name in (configured, _DEFAULT_MODEL_NAME, *_FALLBACK_MODELS):
        if name and name != "gemini-2.0-flash" and name not in names:
            names.append(name)
    return names


def _model_name() -> str:
    return _MODEL_NAME_IN_USE or _model_candidates()[0]


def _is_model_gone(exc: Exception) -> bool:
    text = str(exc).lower()
    return (
        "404" in text
        or "no longer available" in text
        or "not found" in text
        or "is not supported" in text
    )


def _build_model(genai, name: str):
    global _MODEL, _MODEL_NAME_IN_USE
    _MODEL = genai.GenerativeModel(name)
    _MODEL_NAME_IN_USE = name
    logger.info("Gemini model ready: %s", name)
    return _MODEL


def _advance_model() -> bool:
    """Switch to the next fallback model. Returns False when none are left."""
    global _MODEL
    names = _model_candidates()
    try:
        idx = names.index(_MODEL_NAME_IN_USE)
    except ValueError:
        idx = -1
    if idx + 1 >= len(names):
        return False
    try:
        import google.generativeai as genai

        _build_model(genai, names[idx + 1])
        return True
    except Exception as exc:   # noqa: BLE001
        logger.warning("Could not switch Gemini model: %s", exc)
        _MODEL = None
        return False


def _get_model():
    """
    Lazily build and memoise the Gemini model.

    Returns the model, or `None` if any prerequisite is missing.
    """
    global _MODEL
    if _MODEL is not None:
        return _MODEL
    if cache.get(_DISABLED_CACHE_KEY):
        return None

    api_key = (
        getattr(settings, "GEMINI_API_KEY", None)
        or os.getenv("GEMINI_API_KEY")
        or ""
    ).strip()
    if not api_key:
        logger.warning("GEMINI_API_KEY not set – AI search disabled.")
        return None

    try:
        import google.generativeai as genai
    except ImportError:
        logger.warning("google-generativeai not installed – AI search disabled.")
        return None

    try:
        genai.configure(api_key=api_key)
        _build_model(genai, _model_candidates()[0])
    except Exception as exc:   # noqa: BLE001
        logger.error("Failed to initialise Gemini: %s", exc)
        return None
    return _MODEL


# ---------------------------------------------------------------------------
# Robust JSON extraction (fences, prose, nested braces/quotes)
# ---------------------------------------------------------------------------

def _extract_json(raw: str) -> Any:
    """
    Return the first complete JSON value found in `raw`.

    Handles:
        * ```json fenced blocks
        * Leading/trailing prose around a single JSON object or array
        * Nested braces/brackets
        * Escaped quotes inside strings

    Raises ValueError if no valid JSON is found.
    """
    if not raw:
        raise ValueError("empty response")

    text = raw.strip()
    # Strip common fences
    text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s*```\s*$", "", text)

    # Try object first, then array
    for opener, closer in (("{", "}"), ("[", "]")):
        start = text.find(opener)
        if start == -1:
            continue

        depth = 0
        in_str = False
        escape = False

        for i in range(start, len(text)):
            ch = text[i]

            if escape:
                escape = False
                continue

            if in_str:
                if ch == "\\":
                    escape = True
                elif ch == '"':
                    in_str = False
                continue

            # Not inside a string
            if ch == '"':
                in_str = True
            elif ch == opener:
                depth += 1
            elif ch == closer:
                depth -= 1
                if depth == 0:
                    return json.loads(text[start:i + 1])

    # Fallback – assume the whole thing is JSON
    return json.loads(text)


# ---------------------------------------------------------------------------
# Generation helper – wraps the model call with sane defaults & timeout
# ---------------------------------------------------------------------------

def _generate(model, prompt: str) -> Optional[str]:
    """
    Call Gemini with a small generation config and return the text, or None.

    On "model retired / not found" errors it automatically moves to the next
    fallback model; when every model fails AI features are paused for 30
    minutes so pages stop paying for a doomed network call on every request.

    Never raises.
    """
    if cache.get(_DISABLED_CACHE_KEY):
        return None

    try:
        from google.generativeai.types import GenerationConfig  # type: ignore

        cfg = GenerationConfig(temperature=0.1, top_p=0.9, max_output_tokens=1024)
    except Exception:   # noqa: BLE001
        cfg = None
    kwargs = {"generation_config": cfg} if cfg else {}

    for _attempt in range(len(_model_candidates()) + 1):
        try:
            try:
                resp = model.generate_content(
                    prompt, request_options={"timeout": _GENERATION_TIMEOUT_S}, **kwargs
                )
            except TypeError:
                resp = model.generate_content(prompt, **kwargs)

            # Safety-filtered or otherwise empty responses raise on `.text`
            try:
                text = resp.text
            except Exception as exc:   # noqa: BLE001
                logger.warning("Gemini blocked/empty response: %s", exc)
                return None
            return (text or "").strip() or None

        except Exception as exc:   # noqa: BLE001
            logger.warning("Gemini call failed: %s", str(exc)[:300])
            if _is_model_gone(exc) and _advance_model():
                model = _MODEL
                continue
            if _is_model_gone(exc) or "api key" in str(exc).lower() or "permission" in str(exc).lower():
                cache.set(_DISABLED_CACHE_KEY, True, _DISABLED_TTL)
                logger.error("Gemini disabled for 30 minutes; set GEMINI_MODEL / GEMINI_API_KEY correctly.")
            return None
    return None


# ---------------------------------------------------------------------------
# 1. Natural language -> structured filters
# ---------------------------------------------------------------------------

_PARSE_PROMPT = """You convert a user's movie search query into JSON filters.

Return ONLY valid JSON, no prose, no markdown fences. Schema:

{
  "keywords":   [string],
  "content_type": "movie"|"series"|"anime"|"documentary"|"tvshow"|null,
  "genre":      string|null,
  "language":   string|null,
  "year_from":  integer|null,
  "year_to":    integer|null,
  "rating_min": number|null,
  "themes":     [string],
  "sort":       "rating"|"newest"|"views"|null
}

Rules:
- "90s"       -> year_from=1990, year_to=1999.
- "new"/"latest"           -> sort="newest".
- "top rated"/"best"       -> sort="rating".
- "multiverse"             -> themes include "multiverse" and "parallel universe".
- Never invent filters the user did not imply.
- If nothing matches, return {"keywords": [], "themes": []} with nulls.

User query: "%s"
JSON:"""


def parse_query_to_filters(query: str) -> Optional[Dict[str, Any]]:
    """Convert a free-form query into a filter dict, or None on failure."""
    if not query:
        return None

    model = _get_model()
    if not model:
        return None

    cache_key = "gemini:parse:" + hashlib.md5(
        query.encode("utf-8", errors="ignore")
    ).hexdigest()

    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    safe_query = query.replace('"', "'")
    raw = _generate(model, _PARSE_PROMPT % safe_query)
    if not raw:
        return None

    try:
        data = _extract_json(raw)
    except Exception as exc:   # noqa: BLE001
        logger.warning("Gemini parse – invalid JSON: %s | raw=%r", exc, raw[:200])
        return None

    if not isinstance(data, dict):
        logger.warning("Gemini parse – expected dict, got %s", type(data).__name__)
        return None

    # Normalise keys – guarantees downstream code never sees a missing key
    data.setdefault("keywords", [])
    data.setdefault("themes", [])
    data.setdefault("content_type", None)
    data.setdefault("genre", None)
    data.setdefault("language", None)
    data.setdefault("year_from", None)
    data.setdefault("year_to", None)
    data.setdefault("rating_min", None)
    data.setdefault("sort", None)

    cache.set(cache_key, data, _PARSE_CACHE_TTL)
    return data


# ---------------------------------------------------------------------------
# 2. Rank candidate titles
# ---------------------------------------------------------------------------

_RANK_PROMPT = """You are ranking movie candidates for a user.

User query: "%(query)s"

Candidates (JSON list, each has id, title, year, overview):
%(candidates)s

Return ONLY a JSON array of the candidate IDs ordered from best match to
worst, including only candidates that are at least a plausible match.
Example: [42, 7, 18]

JSON:"""


def rank_titles_with_gemini(
    query: str,
    candidates: List[Dict[str, Any]],
) -> Optional[List[int]]:
    """
    Re-rank `candidates` against `query`. Returns the ordered list of ids,
    or None if Gemini is unavailable / failed.

    Results are cached for 15 minutes keyed by query + candidate id set,
    so paginating the same search does not re-hit the API.
    """
    if not query or not candidates:
        return None

    model = _get_model()
    if not model:
        return None

    trimmed = [
        {
            "id": c.get("id"),
            "title": c.get("title"),
            "year": c.get("year"),
            "overview": (c.get("overview") or "")[:280],
        }
        for c in candidates[:_MAX_RANK_CANDIDATES]
        if c.get("id") is not None
    ]
    if len(trimmed) < 2:
        return None

    cache_key = "gemini:rank:" + hashlib.md5(
        (query + "|" + ",".join(str(c["id"]) for c in trimmed))
        .encode("utf-8", errors="ignore")
    ).hexdigest()

    cached = cache.get(cache_key)
    if cached is not None:
        return cached

    safe_query = query.replace('"', "'")
    prompt = _RANK_PROMPT % {
        "query": safe_query,
        "candidates": json.dumps(trimmed, ensure_ascii=False),
    }

    raw = _generate(model, prompt)
    if not raw:
        return None

    try:
        ids = _extract_json(raw)
    except Exception as exc:   # noqa: BLE001
        logger.warning("Gemini rank – invalid JSON: %s | raw=%r", exc, raw[:200])
        return None

    if not isinstance(ids, list):
        return None

    # Coerce to ints, dropping anything that isn't a valid candidate id
    valid = {c["id"] for c in trimmed}
    ordered: List[int] = []
    for i in ids:
        try:
            i_int = int(i)
        except (TypeError, ValueError):
            continue
        if i_int in valid and i_int not in ordered:
            ordered.append(i_int)

    if not ordered:
        return None

    cache.set(cache_key, ordered, _RANK_CACHE_TTL)
    return ordered
