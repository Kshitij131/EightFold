"""
Skill Normalizer — canonical dict lookup → fuzzy match → title-case fallback.

Handles:
- Exact alias lookup (case-insensitive) from SKILL_ALIASES.
- Fuzzy matching against CANONICAL_SKILLS with threshold 85.
- Unknown skills kept as title-case with lower confidence.
"""

from __future__ import annotations

from models.canonical_schema import CANONICAL_SKILLS, SKILL_ALIASES
from models.field_result import FieldResult

try:
    from thefuzz import fuzz
except ImportError:
    fuzz = None  # type: ignore[assignment]


def normalize_skill(
    raw: str,
    source: str = "unknown",
    method: str = "structured_field",
) -> FieldResult:
    """Normalize a single skill name to its canonical form."""
    if not raw or not raw.strip():
        return FieldResult.fail(
            source=source,
            method="skill_normalizer",
            warning="Empty skill value.",
        )

    cleaned = raw.strip()
    lookup_key = cleaned.lower()

    # 1. Exact alias lookup
    if lookup_key in SKILL_ALIASES:
        canonical = SKILL_ALIASES[lookup_key]
        return FieldResult.ok(
            value=canonical,
            confidence=1.0,
            source=source,
            method="dict_lookup",
        )

    # 2. Check if it's already a canonical name (case-insensitive)
    for cs in CANONICAL_SKILLS:
        if cs.lower() == lookup_key:
            return FieldResult.ok(
                value=cs,
                confidence=1.0,
                source=source,
                method="dict_lookup",
            )

    # 3. Fuzzy match against canonical skills
    if fuzz is not None:
        best_match: str | None = None
        best_score: int = 0
        for cs in CANONICAL_SKILLS:
            score = fuzz.ratio(lookup_key, cs.lower())
            if score > best_score:
                best_score = score
                best_match = cs

        if best_match and best_score >= 85:
            return FieldResult.ok(
                value=best_match,
                confidence=0.85,
                source=source,
                method="fuzzy_match",
                warnings=[
                    f"Skill '{cleaned}' fuzzy-matched to '{best_match}' "
                    f"(score={best_score})."
                ],
            )

    # 4. Unknown skill — keep title-cased with lower confidence
    title_cased = cleaned.title()
    return FieldResult.ok(
        value=title_cased,
        confidence=0.50,
        source=source,
        method=method,
        warnings=[f"Unknown skill '{cleaned}' kept as '{title_cased}'."],
    )


def normalize_skills(
    raw_list: list[str],
    source: str = "unknown",
    method: str = "structured_field",
) -> list[FieldResult]:
    """Normalize a list of skill strings."""
    return [
        normalize_skill(s, source=source, method=method)
        for s in raw_list
        if s and s.strip()
    ]


def deduplicate_skills(
    skills: list[dict],
) -> list[dict]:
    """Deduplicate skill dicts by canonical name, merging sources and boosting confidence."""
    seen: dict[str, dict] = {}
    for skill in skills:
        name = skill.get("name", "")
        lower = name.lower()
        if lower in seen:
            existing = seen[lower]
            # Merge sources
            for src in skill.get("sources", []):
                if src not in existing.get("sources", []):
                    existing.setdefault("sources", []).append(src)
            # Boost confidence (cap at 1.0)
            existing["confidence"] = min(
                1.0,
                existing.get("confidence", 0.5) + 0.05,
            )
        else:
            seen[lower] = dict(skill)  # copy
    return list(seen.values())
