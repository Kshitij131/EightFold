"""
Confidence Engine — computes field-level and overall confidence scores.

Formula:
    confidence = source_weight × extraction_weight × agreement_weight × conflict_penalty

Where:
    agreement_weight = 0.70 + (0.30 × num_sources_agree / max(total_sources, 1))
    conflict_penalty = 0.80 if conflict else 1.00
"""

from __future__ import annotations

from typing import Any

from models.canonical_schema import (
    EXTRACTION_WEIGHTS,
    FIELD_CONFIDENCE_WEIGHTS,
    SOURCE_WEIGHTS,
)


def compute_field_confidence(
    source: str,
    method: str,
    num_sources_agree: int = 1,
    total_sources: int = 1,
    has_conflict: bool = False,
) -> float:
    """Compute confidence for a single merged field.

    Args:
        source: The source name (e.g., "csv", "resume").
        method: The extraction method (e.g., "structured_field", "regex_extract").
        num_sources_agree: How many sources agree on this value.
        total_sources: Total number of sources that provided this field.
        has_conflict: Whether there was a conflict during merge.

    Returns:
        Confidence score between 0.0 and 1.0.
    """
    source_weight = SOURCE_WEIGHTS.get(source, 0.50)
    extraction_weight = EXTRACTION_WEIGHTS.get(method, 0.60)

    agreement_weight = 0.70 + (0.30 * num_sources_agree / max(total_sources, 1))

    conflict_penalty = 0.80 if has_conflict else 1.00

    confidence = source_weight * extraction_weight * agreement_weight * conflict_penalty

    return round(min(max(confidence, 0.0), 1.0), 4)


def compute_overall_confidence(
    field_confidences: dict[str, float],
) -> float:
    """Compute overall candidate confidence as a weighted average.

    Args:
        field_confidences: Mapping of field name → confidence score.
            Expected keys: full_name, emails, phones, skills, experience, education.

    Returns:
        Overall confidence score between 0.0 and 1.0.
    """
    total_weight = 0.0
    weighted_sum = 0.0

    for field_name, weight in FIELD_CONFIDENCE_WEIGHTS.items():
        if field_name in field_confidences:
            weighted_sum += weight * field_confidences[field_name]
            total_weight += weight

    if total_weight == 0:
        return 0.0

    return round(weighted_sum / total_weight, 4)


def compute_skill_confidence(
    source: str,
    method: str,
    source_count: int = 1,
    total_sources: int = 1,
) -> float:
    """Compute confidence for a skill entry.

    Skills that appear in multiple sources get a confidence boost.
    """
    base = compute_field_confidence(
        source=source,
        method=method,
        num_sources_agree=source_count,
        total_sources=total_sources,
        has_conflict=False,
    )
    # Boost for multi-source agreement
    if source_count > 1:
        boost = min(0.10 * (source_count - 1), 0.20)
        base = min(base + boost, 1.0)

    return round(base, 4)
