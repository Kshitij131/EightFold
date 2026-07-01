"""
Identity Resolver — determines if source records belong to the same candidate.

For single-candidate mode (all sources passed on CLI for one person),
we assume they're the same candidate.

For future batch/extension mode, uses a composite scoring system
based on email, phone, URL, and name/location similarity.
"""

from __future__ import annotations

from typing import Any

try:
    from thefuzz import fuzz
except ImportError:
    fuzz = None  # type: ignore[assignment]


# Composite score thresholds
AUTO_MERGE_THRESHOLD = 0.75
POSSIBLE_DUPLICATE_THRESHOLD = 0.50


def resolve_identity(
    records: list[dict[str, Any]],
    single_candidate_mode: bool = True,
) -> list[list[int]]:
    """Group source records that belong to the same candidate.

    Args:
        records: List of source-level canonical dicts.
        single_candidate_mode: If True, assume all records = 1 candidate.

    Returns:
        List of groups, where each group is a list of indices into `records`.
    """
    if single_candidate_mode or len(records) <= 1:
        return [list(range(len(records)))]

    # Future: pairwise comparison
    groups: list[list[int]] = []
    assigned: set[int] = set()

    for i in range(len(records)):
        if i in assigned:
            continue
        group = [i]
        assigned.add(i)

        for j in range(i + 1, len(records)):
            if j in assigned:
                continue
            score = _compute_match_score(records[i], records[j])
            if score >= AUTO_MERGE_THRESHOLD:
                group.append(j)
                assigned.add(j)

        groups.append(group)

    return groups


def _compute_match_score(a: dict, b: dict) -> float:
    """Compute a composite identity match score between two records."""
    score = 0.0

    # Exact email match → 1.0
    emails_a = set(e.lower() for e in (a.get("emails") or []))
    emails_b = set(e.lower() for e in (b.get("emails") or []))
    if emails_a & emails_b:
        return 1.0

    # Exact phone match → 0.90
    phones_a = set(a.get("phones") or [])
    phones_b = set(b.get("phones") or [])
    if phones_a & phones_b:
        return 0.90

    # Exact GitHub URL match → 0.90
    github_a = (a.get("links") or {}).get("github")
    github_b = (b.get("links") or {}).get("github")
    if github_a and github_b and github_a.lower() == github_b.lower():
        return 0.90

    # Exact LinkedIn URL match → 0.95
    linkedin_a = (a.get("links") or {}).get("linkedin")
    linkedin_b = (b.get("links") or {}).get("linkedin")
    if linkedin_a and linkedin_b and linkedin_a.lower() == linkedin_b.lower():
        return 0.95

    # Composite score for partial matches
    name_a = (a.get("full_name") or "").lower()
    name_b = (b.get("full_name") or "").lower()
    name_sim = 0.0
    if name_a and name_b and fuzz:
        name_sim = fuzz.ratio(name_a, name_b) / 100.0

    loc_a = a.get("location") or {}
    loc_b = b.get("location") or {}
    loc_match = 0.0
    if loc_a.get("country") and loc_b.get("country"):
        if loc_a["country"] == loc_b["country"]:
            loc_match = 0.5
        if loc_a.get("city") and loc_b.get("city"):
            if loc_a["city"].lower() == loc_b["city"].lower():
                loc_match = 1.0

    title_a = (a.get("headline") or "").lower()
    title_b = (b.get("headline") or "").lower()
    title_sim = 0.0
    if title_a and title_b and fuzz:
        title_sim = fuzz.ratio(title_a, title_b) / 100.0

    exp_a = a.get("experience") or []
    exp_b = b.get("experience") or []
    company_sim = 0.0
    if exp_a and exp_b and fuzz:
        comp_a = (exp_a[0].get("company") or "").lower()
        comp_b = (exp_b[0].get("company") or "").lower()
        if comp_a and comp_b:
            company_sim = fuzz.ratio(comp_a, comp_b) / 100.0

    score = name_sim * 0.40 + loc_match * 0.20 + title_sim * 0.20 + company_sim * 0.20

    return score
