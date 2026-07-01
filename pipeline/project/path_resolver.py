"""
Path Resolver — safely resolves dotted/indexed paths against a canonical record.

Supported path types:
- Simple key:           "full_name"
- Nested key:           "location.country"
- Array index:          "emails[0]"
- Array map:            "skills[].name"
- Nested array index:   "experience[0].summary"
"""

from __future__ import annotations

import re
from typing import Any


# Sentinel value to distinguish "path not found" from actual None values.
class _MissingSentinel:
    """Singleton sentinel for missing values."""

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __repr__(self):
        return "MISSING"

    def __bool__(self):
        return False


MISSING = _MissingSentinel()


# Regex to parse path segments: "key", "key[0]", "key[]"
_SEGMENT_RE = re.compile(
    r"^(?P<key>[a-zA-Z_][a-zA-Z0-9_]*)" r"(?:\[(?P<index>\d*)\])?$"
)


def resolve_path(data: dict[str, Any], path: str) -> Any:
    """Resolve a dotted/indexed path against a data dict.

    Args:
        data: The canonical record dict.
        path: A path string like "emails[0]", "skills[].name", "location.country".

    Returns:
        The resolved value, or MISSING if the path cannot be resolved.
    """
    if not path or not isinstance(data, dict):
        return MISSING

    segments = path.split(".")
    return _resolve_segments(data, segments)


def _resolve_segments(current: Any, segments: list[str]) -> Any:
    """Recursively resolve path segments."""
    if not segments:
        return current

    segment = segments[0]
    remaining = segments[1:]

    match = _SEGMENT_RE.match(segment)
    if not match:
        return MISSING

    key = match.group("key")
    index_str = match.group("index")

    # Navigate to the key
    if isinstance(current, dict):
        if key not in current:
            return MISSING
        value = current[key]
    else:
        return MISSING

    # Handle array indexing / mapping
    if index_str is not None:
        if index_str == "":
            # Array map: key[] means map over array
            if not isinstance(value, list):
                return MISSING
            if not remaining:
                # key[] with no further path — return the list itself
                return value
            # Map remaining path over each element
            results = []
            for item in value:
                resolved = _resolve_segments(item, remaining)
                if resolved is not MISSING:
                    results.append(resolved)
            return results if results else []
        else:
            # Array index: key[N]
            idx = int(index_str)
            if not isinstance(value, list):
                return MISSING
            if idx < 0 or idx >= len(value):
                return MISSING
            value = value[idx]
            # Continue resolving remaining segments
            return _resolve_segments(value, remaining)
    else:
        # Simple key, continue with remaining
        return _resolve_segments(value, remaining)
