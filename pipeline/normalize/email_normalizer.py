"""
Email Normalizer — lowercase, regex validate, discard invalid with warning.
"""

from __future__ import annotations

import re

from models.field_result import FieldResult

# RFC 5322 simplified — good enough for candidate data.
_EMAIL_RE = re.compile(r"^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$")


def normalize_email(raw: str, source: str = "unknown") -> FieldResult:
    """Normalize and validate a single email address."""
    if not raw or not raw.strip():
        return FieldResult.fail(
            source=source,
            method="email_normalizer",
            warning="Empty email value.",
        )

    cleaned = raw.strip().lower()

    if not _EMAIL_RE.match(cleaned):
        return FieldResult.fail(
            source=source,
            method="email_normalizer",
            warning=f"Invalid email discarded: {raw.strip()}",
        )

    return FieldResult.ok(
        value=cleaned,
        confidence=1.0,
        source=source,
        method="structured_field",
    )


def normalize_emails(
    raw_list: list[str],
    source: str = "unknown",
) -> list[FieldResult]:
    """Normalize a list of emails, returning one FieldResult per input."""
    return [normalize_email(e, source=source) for e in raw_list]


def deduplicate_emails(emails: list[str]) -> list[str]:
    """Return deduplicated emails preserving order."""
    seen: set[str] = set()
    result: list[str] = []
    for e in emails:
        low = e.lower()
        if low not in seen:
            seen.add(low)
            result.append(low)
    return result
