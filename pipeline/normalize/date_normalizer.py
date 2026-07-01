"""
Date Normalizer — converts various date representations to YYYY-MM.

Handles:
- "Present" / "Current" / "Now" → None (ongoing)
- Quarter strings like "Q1 2020" → "2020-01"
- Known date formats → YYYY-MM
- Year-only → YYYY-01 with lower confidence
- Unparseable → None with warning
"""

from __future__ import annotations

import re
from typing import Optional

from models.field_result import FieldResult

try:
    from dateutil import parser as dateutil_parser
except ImportError:
    dateutil_parser = None  # type: ignore[assignment]


# Strings that mean "still working here"
_PRESENT_PATTERNS = re.compile(
    r"^(present|current|now|ongoing|today|till date|to date|-)$",
    re.IGNORECASE,
)

# Quarter patterns: Q1 2020, Q2 2021, etc.
_QUARTER_RE = re.compile(
    r"^Q([1-4])\s*(\d{4})$",
    re.IGNORECASE,
)

_QUARTER_TO_MONTH = {"1": "01", "2": "04", "3": "07", "4": "10"}

# Year-only pattern
_YEAR_ONLY_RE = re.compile(r"^(\d{4})$")

# YYYY-MM already
_YYYY_MM_RE = re.compile(r"^(\d{4})-(0[1-9]|1[0-2])$")

# Common date formats to try before dateutil
_KNOWN_FORMATS = [
    "%B %Y",  # January 2020
    "%b %Y",  # Jan 2020
    "%m/%Y",  # 01/2020
    "%Y/%m",  # 2020/01
    "%m-%Y",  # 01-2020
    "%b-%Y",  # Jan-2020
    "%B-%Y",  # January-2020
    "%d/%m/%Y",  # 15/01/2020
    "%m/%d/%Y",  # 01/15/2020
    "%Y-%m-%d",  # 2020-01-15
    "%d-%m-%Y",  # 15-01-2020
    "%b %d, %Y",  # Jan 15, 2020
    "%B %d, %Y",  # January 15, 2020
]


def normalize_date(
    raw: str,
    source: str = "unknown",
) -> FieldResult:
    """Normalize a date string to YYYY-MM format.

    Returns FieldResult with value=None for 'Present'/ongoing dates
    (success=True, because this is an intentional null).
    """
    if not raw or not raw.strip():
        return FieldResult.fail(
            source=source,
            method="date_normalizer",
            warning="Empty date value.",
        )

    cleaned = raw.strip()

    # Check for "Present" / "Current" etc.
    if _PRESENT_PATTERNS.match(cleaned):
        return FieldResult.ok(
            value=None,
            confidence=1.0,
            source=source,
            method="structured_field",
        )

    # Already YYYY-MM
    m = _YYYY_MM_RE.match(cleaned)
    if m:
        return FieldResult.ok(
            value=cleaned,
            confidence=1.0,
            source=source,
            method="structured_field",
        )

    # Quarter strings
    m = _QUARTER_RE.match(cleaned)
    if m:
        quarter, year = m.group(1), m.group(2)
        month = _QUARTER_TO_MONTH[quarter]
        return FieldResult.ok(
            value=f"{year}-{month}",
            confidence=0.90,
            source=source,
            method="regex_extract",
        )

    # Try known date formats
    from datetime import datetime

    for fmt in _KNOWN_FORMATS:
        try:
            dt = datetime.strptime(cleaned, fmt)
            return FieldResult.ok(
                value=dt.strftime("%Y-%m"),
                confidence=0.95,
                source=source,
                method="regex_extract",
            )
        except ValueError:
            continue

    # Year-only
    m = _YEAR_ONLY_RE.match(cleaned)
    if m:
        year = m.group(1)
        return FieldResult.ok(
            value=f"{year}-01",
            confidence=0.70,
            source=source,
            method="regex_extract",
            warnings=[f"Year-only date '{cleaned}' converted to {year}-01."],
        )

    # Fallback: dateutil
    if dateutil_parser:
        try:
            dt = dateutil_parser.parse(cleaned, fuzzy=True)
            return FieldResult.ok(
                value=dt.strftime("%Y-%m"),
                confidence=0.80,
                source=source,
                method="regex_extract",
                warnings=[
                    f"Date '{cleaned}' parsed with dateutil (possibly ambiguous)."
                ],
            )
        except (ValueError, OverflowError):
            pass

    # Last resort: try to find a 4-digit year anywhere
    year_match = re.search(r"\b(19|20)\d{2}\b", cleaned)
    if year_match:
        year = year_match.group(0)
        return FieldResult.ok(
            value=f"{year}-01",
            confidence=0.50,
            source=source,
            method="regex_extract",
            warnings=[
                f"Could only extract year from '{cleaned}'; defaulted to {year}-01."
            ],
        )

    return FieldResult.fail(
        source=source,
        method="date_normalizer",
        warning=f"Could not parse date: {cleaned}",
    )
