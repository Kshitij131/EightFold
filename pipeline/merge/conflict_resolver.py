"""
Conflict Resolver — field-level merge strategies.

Strategies (from plan):
- Source priority: pick value from highest-trust source.
- Merge-all: union all valid unique values (used for emails, phones, skills).
- Fuzzy grouping for names (threshold 85, largest group wins).
"""

from __future__ import annotations

from typing import Any, Optional

from models.canonical_schema import MERGE_ALL_FIELDS, MERGE_PRIORITY

try:
    from thefuzz import fuzz
except ImportError:
    fuzz = None  # type: ignore[assignment]


def resolve_by_priority(
    field_name: str,
    source_values: dict[str, Any],
) -> tuple[Any, str, bool]:
    """Pick the value from the highest-priority source.

    Args:
        field_name: Canonical field name (e.g., "full_name", "headline").
        source_values: Mapping of source_name → value.

    Returns:
        (chosen_value, chosen_source, had_conflict)
    """
    priority = MERGE_PRIORITY.get(field_name, list(source_values.keys()))

    # Filter to sources that have a non-empty value
    available = {
        src: val
        for src, val in source_values.items()
        if val is not None and val != "" and val != []
    }

    if not available:
        return None, "", False

    # Check for conflicts among non-null values
    unique_values = set()
    for val in available.values():
        if isinstance(val, (list, dict)):
            unique_values.add(str(val))
        else:
            unique_values.add(str(val).lower().strip())

    has_conflict = len(unique_values) > 1

    # Pick from priority order
    for src in priority:
        if src in available:
            return available[src], src, has_conflict

    # Fallback: first available
    src = next(iter(available))
    return available[src], src, has_conflict


def merge_all_values(
    field_name: str,
    source_values: dict[str, list],
) -> tuple[list, list[str], bool]:
    """Merge all values from all sources (union).

    Used for emails, phones.

    Args:
        field_name: Canonical field name.
        source_values: Mapping of source_name → list of values.

    Returns:
        (merged_list, contributing_sources, had_conflict)
    """
    merged: list = []
    seen: set[str] = set()
    sources: list[str] = []

    priority = MERGE_PRIORITY.get(field_name, list(source_values.keys()))

    # Process in priority order
    for src in priority:
        if src not in source_values:
            continue
        vals = source_values[src]
        if not vals:
            continue
        for v in vals:
            key = str(v).lower().strip() if isinstance(v, str) else str(v)
            if key not in seen:
                seen.add(key)
                merged.append(v)
                if src not in sources:
                    sources.append(src)

    # Also pick up any sources not in the priority list
    for src, vals in source_values.items():
        if src in priority:
            continue
        if not vals:
            continue
        for v in vals:
            key = str(v).lower().strip() if isinstance(v, str) else str(v)
            if key not in seen:
                seen.add(key)
                merged.append(v)
                if src not in sources:
                    sources.append(src)

    return merged, sources, False


def resolve_name_conflict(
    source_values: dict[str, str],
) -> tuple[str | None, str, bool, list[str]]:
    """Resolve name conflicts using fuzzy grouping.

    Groups similar names (threshold 85), picks the largest group,
    then applies source priority within that group.

    Returns:
        (chosen_name, chosen_source, had_conflict, alternate_names)
    """
    available = {
        src: val
        for src, val in source_values.items()
        if val is not None and val.strip()
    }

    if not available:
        return None, "", False, []

    if len(available) == 1:
        src = next(iter(available))
        return available[src], src, False, []

    names = list(available.values())
    sources = list(available.keys())

    # If no fuzzy library, fall back to simple priority
    if fuzz is None:
        return resolve_by_priority("full_name", available)[:2] + (
            len(set(n.lower() for n in names)) > 1,
            list(set(names)),
        )

    # Build fuzzy groups
    groups: list[list[int]] = []
    assigned: set[int] = set()

    for i in range(len(names)):
        if i in assigned:
            continue
        group = [i]
        assigned.add(i)
        for j in range(i + 1, len(names)):
            if j in assigned:
                continue
            score = fuzz.ratio(names[i].lower(), names[j].lower())
            if score >= 85:
                group.append(j)
                assigned.add(j)
        groups.append(group)

    # Pick largest group
    largest_group = max(groups, key=len)
    has_conflict = len(groups) > 1

    # Within the largest group, apply source priority
    priority = MERGE_PRIORITY.get("full_name", list(available.keys()))
    chosen_name = None
    chosen_source = ""

    for src in priority:
        for idx in largest_group:
            if sources[idx] == src:
                chosen_name = names[idx]
                chosen_source = src
                break
        if chosen_name:
            break

    if not chosen_name:
        idx = largest_group[0]
        chosen_name = names[idx]
        chosen_source = sources[idx]

    # Collect alternate names from other groups
    alternates = []
    for group in groups:
        if group is not largest_group:
            for idx in group:
                alternates.append(names[idx])

    return chosen_name, chosen_source, has_conflict, alternates


def merge_skills(
    source_values: dict[str, list[dict]],
) -> tuple[list[dict], bool]:
    """Merge skills from all sources.

    Skills are additive. Duplicates are merged by canonical name,
    sources are tracked, and confidence increases with multi-source agreement.

    Args:
        source_values: Mapping of source_name → list of skill dicts.
            Each skill dict: {"name": str, "confidence": float, "sources": [str]}

    Returns:
        (merged_skills, had_conflict)
    """
    merged: dict[str, dict] = {}  # lowercase name → skill dict

    for src, skills in source_values.items():
        for skill in skills:
            name = skill.get("name", "")
            if not name:
                continue
            lower = name.lower()

            if lower in merged:
                existing = merged[lower]
                # Add source
                if src not in existing.get("sources", []):
                    existing.setdefault("sources", []).append(src)
                # Boost confidence (cap at 1.0)
                existing["confidence"] = min(
                    1.0,
                    existing.get("confidence", 0.5) + 0.05,
                )
            else:
                merged[lower] = {
                    "name": name,
                    "confidence": skill.get("confidence", 0.50),
                    "sources": [src],
                }

    return list(merged.values()), False


def merge_experience(
    source_values: dict[str, list[dict]],
) -> tuple[list[dict], str, bool]:
    """Merge experience entries from all sources.

    Uses source priority for the primary list, then appends
    non-duplicate entries from other sources.

    Returns:
        (merged_experience, primary_source, had_conflict)
    """
    priority = MERGE_PRIORITY.get("experience", list(source_values.keys()))

    primary_source = ""
    merged: list[dict] = []
    seen_keys: set[str] = set()

    for src in priority:
        if src not in source_values:
            continue
        entries = source_values[src]
        if not entries:
            continue

        if not primary_source:
            primary_source = src

        for entry in entries:
            # Create a dedup key from company + title
            company = (entry.get("company") or "").lower().strip()
            title = (entry.get("title") or "").lower().strip()
            key = f"{company}|{title}"

            if key not in seen_keys or key == "|":
                seen_keys.add(key)
                merged.append(entry)

    has_conflict = sum(1 for v in source_values.values() if v) > 1

    return merged, primary_source, has_conflict


def merge_education(
    source_values: dict[str, list[dict]],
) -> tuple[list[dict], str, bool]:
    """Merge education entries (same strategy as experience)."""
    priority = MERGE_PRIORITY.get("education", list(source_values.keys()))

    primary_source = ""
    merged: list[dict] = []
    seen_keys: set[str] = set()

    for src in priority:
        if src not in source_values:
            continue
        entries = source_values[src]
        if not entries:
            continue

        if not primary_source:
            primary_source = src

        for entry in entries:
            institution = (entry.get("institution") or "").lower().strip()
            degree = (entry.get("degree") or "").lower().strip()
            key = f"{institution}|{degree}"

            if key not in seen_keys or key == "|":
                seen_keys.add(key)
                merged.append(entry)

    has_conflict = sum(1 for v in source_values.values() if v) > 1

    return merged, primary_source, has_conflict
