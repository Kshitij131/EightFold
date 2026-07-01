"""
Merger — orchestrates conflict resolution, confidence scoring, and provenance
to build the single canonical merged profile from multiple source records.
"""

from __future__ import annotations

import hashlib
import json
from typing import Any

from models.canonical_schema import (
    MERGE_PRIORITY,
    SOURCE_WEIGHTS,
    empty_canonical_record,
)
from pipeline.merge.confidence_engine import (
    compute_field_confidence,
    compute_overall_confidence,
)
from pipeline.merge.conflict_resolver import (
    merge_all_values,
    merge_education,
    merge_experience,
    merge_skills,
    resolve_by_priority,
    resolve_name_conflict,
)


def merge_sources(
    source_records: dict[str, dict[str, Any]],
) -> dict[str, Any]:
    """Merge multiple source-level canonical records into one profile.

    Args:
        source_records: Mapping of source_name → source-level canonical dict.
            Only includes sources that succeeded extraction.

    Returns:
        The merged canonical record with provenance and overall_confidence.
    """
    if not source_records:
        record = empty_canonical_record()
        record["candidate_id"] = _generate_candidate_id({})
        return record

    record = empty_canonical_record()
    provenance: list[dict] = []
    field_confidences: dict[str, float] = {}
    total_sources = len(source_records)
    warnings: list[str] = []

    # ---- full_name ----
    name_values = {
        src: data.get("full_name")
        for src, data in source_records.items()
        if data.get("full_name")
    }
    if name_values:
        chosen, src, conflict, alternates = resolve_name_conflict(name_values)
        record["full_name"] = chosen
        conf = compute_field_confidence(
            source=src,
            method="structured_field",
            num_sources_agree=sum(
                1
                for v in name_values.values()
                if v and v.lower() == (chosen or "").lower()
            ),
            total_sources=len(name_values),
            has_conflict=conflict,
        )
        field_confidences["full_name"] = conf
        provenance.append(
            {
                "field": "full_name",
                "source": src,
                "method": "structured_field",
                "confidence": conf,
            }
        )
        if alternates:
            warnings.append(
                f"Name conflict: chose '{chosen}', alternates: {alternates}"
            )

    # ---- emails ----
    email_values = {src: data.get("emails", []) for src, data in source_records.items()}
    email_values = {k: v for k, v in email_values.items() if v}
    if email_values:
        merged_emails, email_sources, _ = merge_all_values("emails", email_values)
        record["emails"] = merged_emails
        conf = compute_field_confidence(
            source=email_sources[0] if email_sources else "unknown",
            method="structured_field",
            num_sources_agree=len(email_sources),
            total_sources=total_sources,
            has_conflict=False,
        )
        field_confidences["emails"] = conf
        provenance.append(
            {
                "field": "emails",
                "source": ", ".join(email_sources),
                "method": "structured_field",
                "confidence": conf,
            }
        )

    # ---- phones ----
    phone_values = {src: data.get("phones", []) for src, data in source_records.items()}
    phone_values = {k: v for k, v in phone_values.items() if v}
    if phone_values:
        merged_phones, phone_sources, _ = merge_all_values("phones", phone_values)
        record["phones"] = merged_phones
        conf = compute_field_confidence(
            source=phone_sources[0] if phone_sources else "unknown",
            method="structured_field",
            num_sources_agree=len(phone_sources),
            total_sources=total_sources,
            has_conflict=False,
        )
        field_confidences["phones"] = conf
        provenance.append(
            {
                "field": "phones",
                "source": ", ".join(phone_sources),
                "method": "structured_field",
                "confidence": conf,
            }
        )

    # ---- headline ----
    headline_values = {
        src: data.get("headline")
        for src, data in source_records.items()
        if data.get("headline")
    }
    if headline_values:
        chosen, src, conflict = resolve_by_priority("headline", headline_values)
        record["headline"] = chosen
        conf = compute_field_confidence(
            source=src,
            method="structured_field",
            num_sources_agree=_count_agreement(headline_values, chosen),
            total_sources=len(headline_values),
            has_conflict=conflict,
        )
        provenance.append(
            {
                "field": "headline",
                "source": src,
                "method": "structured_field",
                "confidence": conf,
            }
        )

    # ---- years_experience ----
    ye_values = {
        src: data.get("years_experience")
        for src, data in source_records.items()
        if data.get("years_experience") is not None
    }
    if ye_values:
        chosen, src, conflict = resolve_by_priority("years_experience", ye_values)
        record["years_experience"] = chosen
        conf = compute_field_confidence(
            source=src,
            method="structured_field",
            num_sources_agree=_count_agreement(ye_values, chosen),
            total_sources=len(ye_values),
            has_conflict=conflict,
        )
        provenance.append(
            {
                "field": "years_experience",
                "source": src,
                "method": "structured_field",
                "confidence": conf,
            }
        )

    # ---- location ----
    loc_values = {
        src: data.get("location")
        for src, data in source_records.items()
        if data.get("location")
        and any(data["location"].get(k) for k in ("city", "region", "country"))
    }
    if loc_values:
        chosen, src, conflict = resolve_by_priority("location", loc_values)
        record["location"] = chosen
        conf = compute_field_confidence(
            source=src,
            method="structured_field",
            num_sources_agree=1,
            total_sources=len(loc_values),
            has_conflict=conflict,
        )
        provenance.append(
            {
                "field": "location",
                "source": src,
                "method": "structured_field",
                "confidence": conf,
            }
        )

    # ---- links ----
    _merge_link_field(record, source_records, provenance, "github", "links.github")
    _merge_link_field(
        record, source_records, provenance, "portfolio", "links.portfolio"
    )
    _merge_link_field(record, source_records, provenance, "linkedin", "links.linkedin")

    # Collect "other" links
    other_links: list[str] = []
    seen_links: set[str] = set()
    for src, data in source_records.items():
        for link in (data.get("links") or {}).get("other", []):
            if link and link.lower() not in seen_links:
                seen_links.add(link.lower())
                other_links.append(link)
    record["links"]["other"] = other_links

    # ---- skills ----
    skill_values = {src: data.get("skills", []) for src, data in source_records.items()}
    skill_values = {k: v for k, v in skill_values.items() if v}
    if skill_values:
        merged_skills, _ = merge_skills(skill_values)

        # Extract evidence snippet
        all_evidence = []
        for s in merged_skills:
            if "evidence_snippet" in s:
                ev = s.pop("evidence_snippet")
                if ev:
                    all_evidence.append(str(ev))

        record["skills"] = merged_skills
        avg_conf = (
            sum(s.get("confidence", 0.5) for s in merged_skills) / len(merged_skills)
            if merged_skills
            else 0.0
        )
        field_confidences["skills"] = avg_conf
        all_skill_sources = set()
        for s in merged_skills:
            all_skill_sources.update(s.get("sources", []))

        method_str = "merge_all"
        if all_evidence:
            method_str += f" (Evidence: '{' | '.join(all_evidence)}')"

        provenance.append(
            {
                "field": "skills",
                "source": ", ".join(sorted(all_skill_sources)),
                "method": method_str,
                "confidence": round(avg_conf, 4),
            }
        )

    # ---- experience ----
    exp_values = {
        src: data.get("experience", []) for src, data in source_records.items()
    }
    exp_values = {k: v for k, v in exp_values.items() if v}
    if exp_values:
        merged_exp, primary_src, conflict = merge_experience(exp_values)

        # Extract evidence snippet
        all_evidence = []
        for exp in merged_exp:
            if "evidence_snippet" in exp:
                ev = exp.pop("evidence_snippet")
                if ev:
                    all_evidence.append(str(ev))

        record["experience"] = merged_exp
        conf = compute_field_confidence(
            source=primary_src,
            method="structured_field",
            num_sources_agree=1,
            total_sources=len(exp_values),
            has_conflict=conflict,
        )
        field_confidences["experience"] = conf

        method_str = "structured_field"
        if all_evidence:
            method_str += f" (Evidence: '{' | '.join(all_evidence)}')"

        provenance.append(
            {
                "field": "experience",
                "source": primary_src,
                "method": method_str,
                "confidence": conf,
            }
        )

    # ---- education ----
    edu_values = {
        src: data.get("education", []) for src, data in source_records.items()
    }
    edu_values = {k: v for k, v in edu_values.items() if v}
    if edu_values:
        merged_edu, primary_src, conflict = merge_education(edu_values)

        # Extract evidence snippet
        all_evidence = []
        for edu in merged_edu:
            if "evidence_snippet" in edu:
                ev = edu.pop("evidence_snippet")
                if ev:
                    all_evidence.append(str(ev))

        record["education"] = merged_edu
        conf = compute_field_confidence(
            source=primary_src,
            method="structured_field",
            num_sources_agree=1,
            total_sources=len(edu_values),
            has_conflict=conflict,
        )
        field_confidences["education"] = conf

        method_str = "structured_field"
        if all_evidence:
            method_str += f" (Evidence: '{' | '.join(all_evidence)}')"

        provenance.append(
            {
                "field": "education",
                "source": primary_src,
                "method": method_str,
                "confidence": conf,
            }
        )

    # ---- overall_confidence ----
    record["overall_confidence"] = compute_overall_confidence(field_confidences)

    # ---- provenance ----
    record["provenance"] = provenance

    # ---- candidate_id ----
    record["candidate_id"] = _generate_candidate_id(record)

    return record


# ---------------------------------------------------------------------------
# Internal Helpers
# ---------------------------------------------------------------------------


def _merge_link_field(
    record: dict,
    source_records: dict[str, dict],
    provenance: list[dict],
    link_key: str,
    field_name: str,
) -> None:
    """Merge a single link field (github, portfolio, linkedin)."""
    values = {
        src: (data.get("links") or {}).get(link_key)
        for src, data in source_records.items()
        if (data.get("links") or {}).get(link_key)
    }
    if values:
        chosen, src, conflict = resolve_by_priority(field_name, values)
        record["links"][link_key] = chosen
        provenance.append(
            {
                "field": field_name,
                "source": src,
                "method": "structured_field",
                "confidence": compute_field_confidence(
                    source=src,
                    method="structured_field",
                    num_sources_agree=_count_agreement(values, chosen),
                    total_sources=len(values),
                    has_conflict=conflict,
                ),
            }
        )


def _count_agreement(values: dict[str, Any], chosen: Any) -> int:
    """Count how many sources agree with the chosen value."""
    if chosen is None:
        return 0
    count = 0
    chosen_str = str(chosen).lower().strip()
    for v in values.values():
        if str(v).lower().strip() == chosen_str:
            count += 1
    return count


def _generate_candidate_id(record: dict) -> str:
    """Generate a deterministic candidate ID from strong identity signals."""
    signals = []

    # Use email as the strongest signal
    emails = record.get("emails", [])
    if emails:
        signals.append(emails[0].lower())

    # Name as secondary signal
    name = record.get("full_name")
    if name:
        signals.append(name.lower().strip())

    # Phone as tertiary
    phones = record.get("phones", [])
    if phones:
        signals.append(phones[0])

    if not signals:
        signals.append("unknown_candidate")

    identity_str = "|".join(signals)
    return hashlib.sha256(identity_str.encode()).hexdigest()[:16]
