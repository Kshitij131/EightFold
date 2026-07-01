"""
Notes Extractor — transforms recruiter notes into a canonical source record.

Uses the shared LLM extractor (Gemini Flash) with regex fallback.
This is the ONLY source that uses an LLM.
"""

from __future__ import annotations

from models.canonical_schema import empty_source_record
from models.source_result import SourceResult
from pipeline.extract.llm_extractor import extract_with_llm
from pipeline.normalize.email_normalizer import normalize_email
from pipeline.normalize.location_normalizer import normalize_location
from pipeline.normalize.name_normalizer import normalize_name
from pipeline.normalize.phone_normalizer import normalize_phone
from pipeline.normalize.skill_normalizer import normalize_skill


class NotesExtractor:
    """Extract canonical source record from recruiter notes."""

    SOURCE = "recruiter_notes"

    def extract(self, source_result: SourceResult) -> SourceResult:
        """Transform loaded notes text into a canonical source record."""
        if not source_result.success or not source_result.data:
            return source_result

        text: str = source_result.data.get("raw_text", "")
        if not text.strip():
            return SourceResult.fail(
                source_name=self.SOURCE,
                error="No text content in notes.",
            )

        warnings: list[str] = list(source_result.warnings)

        # Extract using LLM (or fallback)
        extracted, llm_warnings = extract_with_llm(text)
        warnings.extend(llm_warnings)

        if extracted is None:
            return SourceResult.fail(
                source_name=self.SOURCE,
                error="Could not extract structured data from notes.",
                warnings=warnings,
            )

        # Build canonical source record
        record = empty_source_record()

        # --- full_name ---
        raw_name = extracted.get("full_name")
        if raw_name and isinstance(raw_name, str) and raw_name.strip():
            name_result = normalize_name(raw_name, source=self.SOURCE)
            record["full_name"] = name_result.value
            warnings.extend(name_result.warnings)

        # --- emails ---
        raw_emails = extracted.get("emails", [])
        if isinstance(raw_emails, list):
            valid_emails = []
            for e in raw_emails:
                if isinstance(e, str) and e.strip():
                    result = normalize_email(e, source=self.SOURCE)
                    if result.success:
                        valid_emails.append(result.value)
                    warnings.extend(result.warnings)
            record["emails"] = valid_emails

        # --- phones ---
        raw_phones = extracted.get("phones", [])
        if isinstance(raw_phones, list):
            valid_phones = []
            for p in raw_phones:
                if isinstance(p, str) and p.strip():
                    result = normalize_phone(p, source=self.SOURCE)
                    if result.success and result.value:
                        valid_phones.append(result.value)
                    warnings.extend(result.warnings)
            record["phones"] = valid_phones

        # --- headline ---
        raw_headline = extracted.get("headline")
        if raw_headline and isinstance(raw_headline, str) and raw_headline.strip():
            record["headline"] = raw_headline.strip()

        # --- years_experience ---
        raw_ye = extracted.get("years_experience")
        if raw_ye is not None:
            try:
                record["years_experience"] = int(raw_ye)
            except (ValueError, TypeError):
                warnings.append(f"Could not parse years_experience: {raw_ye}")

        # --- skills ---
        raw_skills = extracted.get("skills", [])
        if isinstance(raw_skills, list):
            for s in raw_skills:
                # s can be a dict (from Pydantic) or a string (from fallback regex)
                skill_name = None
                evidence = None
                if isinstance(s, dict):
                    skill_name = s.get("name")
                    evidence = s.get("evidence_snippet")
                elif isinstance(s, str):
                    skill_name = s

                if isinstance(skill_name, str) and skill_name.strip():
                    skill_result = normalize_skill(
                        skill_name, source=self.SOURCE, method="llm_extract"
                    )
                    if skill_result.success:
                        skill_entry = {
                            "name": skill_result.value,
                            "confidence": skill_result.confidence
                            * 0.80,  # Lower trust for LLM
                            "sources": [self.SOURCE],
                        }
                        if evidence:
                            skill_entry["evidence_snippet"] = evidence
                        record["skills"].append(skill_entry)
                    warnings.extend(skill_result.warnings)

        # --- location ---
        raw_location = extracted.get("location")
        if raw_location and isinstance(raw_location, str) and raw_location.strip():
            loc_result = normalize_location(raw_location, source=self.SOURCE)
            if loc_result.success:
                record["location"] = loc_result.value
            warnings.extend(loc_result.warnings)

        # --- experience ---
        raw_experience = extracted.get("experience", [])
        if isinstance(raw_experience, list):
            for exp in raw_experience:
                if isinstance(exp, dict):
                    exp_entry = {
                        "company": exp.get("company"),
                        "title": exp.get("title"),
                        "start": exp.get("start"),
                        "end": exp.get("end"),
                        "summary": exp.get("summary"),
                    }
                    if exp.get("evidence_snippet"):
                        exp_entry["evidence_snippet"] = exp["evidence_snippet"]
                    record["experience"].append(exp_entry)

        # --- education ---
        raw_education = extracted.get("education", [])
        if isinstance(raw_education, list):
            for edu in raw_education:
                if isinstance(edu, dict):
                    edu_entry = {
                        "institution": edu.get("institution"),
                        "degree": edu.get("degree"),
                        "field": edu.get("field"),
                        "end_year": edu.get("end_year"),
                    }
                    if edu.get("evidence_snippet"):
                        edu_entry["evidence_snippet"] = edu["evidence_snippet"]
                    record["education"].append(edu_entry)

        # --- links ---
        linkedin = extracted.get("linkedin_url")
        if linkedin and isinstance(linkedin, str):
            record["links"]["linkedin"] = linkedin

        github = extracted.get("github_url")
        if github and isinstance(github, str):
            record["links"]["github"] = github

        return SourceResult.ok(
            source_name=self.SOURCE,
            data=record,
            warnings=warnings,
        )
