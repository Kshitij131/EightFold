"""
Name Normalizer — strip, collapse whitespace, title-case.
"""

from __future__ import annotations

import re

from models.field_result import FieldResult


def normalize_name(raw: str, source: str = "unknown") -> FieldResult:
    """Normalize a raw name string.

    Steps:
    1. Strip leading/trailing whitespace.
    2. Collapse internal whitespace to single spaces.
    3. Title-case.
    """
    if not raw or not raw.strip():
        return FieldResult.fail(
            source=source,
            method="name_normalizer",
            warning="Empty name value.",
        )

    cleaned = re.sub(r"\s+", " ", raw.strip())
    title_cased = cleaned.title()

    warnings: list[str] = []
    if cleaned != raw.strip():
        warnings.append("Collapsed extra whitespace in name.")

    return FieldResult.ok(
        value=title_cased,
        confidence=1.0,
        source=source,
        method="structured_field",
        warnings=warnings,
    )
