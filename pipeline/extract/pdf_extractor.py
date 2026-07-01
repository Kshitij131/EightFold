"""
PDF Extractor — Two-Step LLM-First resume parser.

Primary Extraction: Uses Gemini LLM with temperature=0 to parse raw text into JSON.
Fallback: Basic regex contact info extraction if the LLM fails.
"""

from __future__ import annotations

import json
import re
from typing import Any

from google import genai
from google.genai import types
from google.genai.errors import APIError
from pydantic import ValidationError

from models.canonical_schema import CANONICAL_SKILLS, SKILL_ALIASES, empty_source_record
from models.pydantic_schema import CandidateProfile
from models.source_result import SourceResult
from pipeline.normalize.date_normalizer import normalize_date
from pipeline.normalize.email_normalizer import normalize_email
from pipeline.normalize.location_normalizer import normalize_location
from pipeline.normalize.name_normalizer import normalize_name
from pipeline.normalize.phone_normalizer import normalize_phone
from pipeline.normalize.skill_normalizer import normalize_skill

# ---------- Regex patterns for Fallback ----------

_EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}")

_PHONE_RE = re.compile(
    r"(?:\+?\d{1,3}[\s\-.]?)?"  # optional country code
    r"(?:\(?\d{2,4}\)?[\s\-.]?)?"  # optional area code
    r"\d{3,4}[\s\-.]?\d{3,4}"  # main number
)

_URL_RE = re.compile(r"https?://[^\s,)\"'<>]+|" r"www\.[^\s,)\"'<>]+")

_LINKEDIN_RE = re.compile(r"linkedin\.com/in/[\w\-]+", re.IGNORECASE)
_GITHUB_RE = re.compile(r"github\.com/[\w\-]+", re.IGNORECASE)


class PdfExtractor:
    """Extract canonical source record from PDF text using LLM first, falling back to regex."""

    SOURCE = "resume"
    _MODEL_NAME = "gemini-3.1-flash-lite"

    def __init__(self):
        self.client = genai.Client()

    def extract(self, source_result: SourceResult) -> SourceResult:
        """Transform loaded PDF text into a canonical source record."""
        if not source_result.success or not source_result.data:
            return source_result

        text: str = source_result.data.get("raw_text", "")
        if not text.strip():
            return SourceResult.fail(
                source_name=self.SOURCE,
                error="No text content in PDF.",
            )

        warnings: list[str] = list(source_result.warnings)

        # --- LLM-First Extraction ---
        llm_data = self._try_llm_extraction(text, warnings)

        if llm_data:
            # LLM succeeded, normalize the data
            record = self._normalize_llm_data(llm_data, text, warnings)
            return SourceResult.ok(
                source_name=self.SOURCE,
                data=record,
                warnings=warnings,
            )

        # --- Regex Fallback ---
        warnings.append(
            "LLM extraction failed. Fell back to basic regex contact parsing."
        )
        record = self._fallback_regex_extraction(text, warnings)

        return SourceResult.ok(
            source_name=self.SOURCE,
            data=record,
            warnings=warnings,
        )

    def _try_llm_extraction(self, text: str, warnings: list[str]) -> dict | None:
        """Attempt to extract data using LLM with 1 retry on validation failure."""
        prompt = (
            "You are an expert resume parser. Extract the candidate profile from the provided resume text.\n"
            "Important instructions:\n"
            "1. Missing values MUST strictly be `null` or `[]`.\n"
            "2. Do not invent data.\n"
            "3. For skills, experience, and education, include exact quotes from the resume text in the `evidence_snippet` field.\n\n"
            f"Resume Text:\n{text}"
        )

        config = types.GenerateContentConfig(
            temperature=0.0,
            response_mime_type="application/json",
            response_schema=CandidateProfile,
        )

        for attempt in range(2):
            try:
                response = self.client.models.generate_content(
                    model=self._MODEL_NAME, contents=prompt, config=config
                )

                if not response.text:
                    warnings.append(f"LLM attempt {attempt + 1}: Empty response.")
                    continue

                data = json.loads(response.text)

                # Validation using Pydantic
                profile = CandidateProfile.model_validate(data)
                return profile.model_dump()

            except json.JSONDecodeError as e:
                warnings.append(
                    f"LLM validation failed (JSON decode error) attempt {attempt + 1}: {e}"
                )
            except ValidationError as e:
                warnings.append(
                    f"LLM validation failed (Pydantic schema mismatch) attempt {attempt + 1}: {e}"
                )
            except APIError as e:
                warnings.append(
                    f"LLM extraction failed (API error) attempt {attempt + 1}: {e}"
                )

        return None

    def _normalize_llm_data(
        self, llm_data: dict, text: str, warnings: list[str]
    ) -> dict:
        """Normalize the LLM extracted data and apply confidence scores."""
        record = empty_source_record()

        # Base confidence for LLM extraction from PDF: 0.90 * 0.80 = 0.72
        base_confidence = 0.72

        # Name
        if llm_data.get("full_name"):
            result = normalize_name(llm_data["full_name"], source=self.SOURCE)
            record["full_name"] = result.value
            warnings.extend(result.warnings)

        # Emails
        if llm_data.get("emails"):
            valid_emails = []
            for e in llm_data["emails"]:
                if not e:
                    continue
                result = normalize_email(str(e), source=self.SOURCE)
                if result.success:
                    valid_emails.append(result.value)
                warnings.extend(result.warnings)
            record["emails"] = list(dict.fromkeys(valid_emails))

        # Phones
        if llm_data.get("phones"):
            valid_phones = []
            for p in llm_data["phones"]:
                if not p:
                    continue
                result = normalize_phone(str(p), source=self.SOURCE)
                if result.success and result.value not in valid_phones:
                    valid_phones.append(result.value)
                warnings.extend(result.warnings)
            record["phones"] = valid_phones

        # Location
        loc_data = llm_data.get("location")
        if isinstance(loc_data, dict):
            parts = [
                loc_data.get("city"),
                loc_data.get("region"),
                loc_data.get("country"),
            ]
            raw_loc = ", ".join([str(p) for p in parts if p])
            if raw_loc:
                loc_res = normalize_location(raw_loc, source=self.SOURCE)
                record["location"] = loc_res.value
                warnings.extend(loc_res.warnings)

        # Years Experience
        if isinstance(llm_data.get("years_experience"), int):
            record["years_experience"] = llm_data["years_experience"]

        # Skills
        if llm_data.get("skills"):
            updated_skills = []
            for skill_val in llm_data.get("skills", []):
                # Handle both string and dict from LLM
                skill_name = None
                evidence = None
                if isinstance(skill_val, str):
                    skill_name = skill_val
                elif isinstance(skill_val, dict):
                    skill_name = skill_val.get("name")
                    evidence = skill_val.get("evidence_snippet")

                if not skill_name:
                    continue

                result = normalize_skill(skill_name, source=self.SOURCE)
                if result.success:
                    # Ensure we create a dict for the final record
                    new_skill = {
                        "name": result.value,
                        "confidence": base_confidence,
                        "sources": [self.SOURCE],
                    }
                    if evidence:
                        new_skill["evidence_snippet"] = evidence
                    updated_skills.append(new_skill)
                warnings.extend(result.warnings)
            record["skills"] = updated_skills

        # Experience
        if llm_data.get("experience"):
            for exp in llm_data["experience"]:
                if not isinstance(exp, dict):
                    continue

                norm_exp = {
                    "company": exp.get("company"),
                    "title": exp.get("title"),
                    "start": None,
                    "end": None,
                    "summary": exp.get("summary"),
                }

                if exp.get("start"):
                    res = normalize_date(str(exp["start"]), source=self.SOURCE)
                    norm_exp["start"] = res.value if res.success else None
                if exp.get("end"):
                    res = normalize_date(str(exp["end"]), source=self.SOURCE)
                    norm_exp["end"] = res.value if res.success else None
                if exp.get("evidence_snippet"):
                    norm_exp["evidence_snippet"] = exp["evidence_snippet"]

                record["experience"].append(norm_exp)

        # Education
        if llm_data.get("education"):
            for edu in llm_data["education"]:
                if not isinstance(edu, dict):
                    continue
                edu_entry = {
                    "institution": edu.get("institution"),
                    "degree": edu.get("degree"),
                    "field": edu.get("field"),
                    "end_year": (
                        edu.get("end_year")
                        if isinstance(edu.get("end_year"), int)
                        else None
                    ),
                }
                if edu.get("evidence_snippet"):
                    edu_entry["evidence_snippet"] = edu["evidence_snippet"]
                record["education"].append(edu_entry)

        # Extract Links using regex since the LLM schema doesn't include them
        self._extract_links(text, record)

        return record

    def _extract_links(self, text: str, record: dict):
        urls = _URL_RE.findall(text)
        for url in urls:
            url = url.rstrip(".")
            if _LINKEDIN_RE.search(url):
                if not record["links"]["linkedin"]:
                    record["links"]["linkedin"] = (
                        url if url.startswith("http") else f"https://{url}"
                    )
            elif _GITHUB_RE.search(url):
                if not record["links"]["github"]:
                    record["links"]["github"] = (
                        url if url.startswith("http") else f"https://{url}"
                    )
            else:
                if url not in record["links"]["other"]:
                    record["links"]["other"].append(url)

        if not record["links"]["portfolio"] and record["links"]["other"]:
            record["links"]["portfolio"] = record["links"]["other"][0]

    def _fallback_regex_extraction(self, text: str, warnings: list[str]) -> dict:
        """Extract only basic contact info using regex if LLM fails."""
        record = empty_source_record()
        lines = text.split("\n")

        # Name
        name = self._extract_name(lines)
        if name:
            name_result = normalize_name(name, source=self.SOURCE)
            record["full_name"] = name_result.value
            warnings.extend(name_result.warnings)

        # Emails
        emails = _EMAIL_RE.findall(text)
        if emails:
            valid_emails = []
            for e in emails:
                result = normalize_email(e, source=self.SOURCE)
                if result.success:
                    valid_emails.append(result.value)
                warnings.extend(result.warnings)
            record["emails"] = list(dict.fromkeys(valid_emails))

        # Phones
        phones = _PHONE_RE.findall(text)
        if phones:
            valid_phones = []
            for p in phones:
                p_clean = p.strip()
                if len(re.sub(r"\D", "", p_clean)) >= 7:
                    result = normalize_phone(p_clean, source=self.SOURCE)
                    if result.success and result.value not in valid_phones:
                        valid_phones.append(result.value)
                    warnings.extend(result.warnings)
            record["phones"] = valid_phones

        # Links
        self._extract_links(text, record)

        return record

    @staticmethod
    def _extract_name(lines: list[str]) -> str | None:
        """Heuristic: first non-empty, non-header line that looks like a name."""
        for line in lines[:10]:
            cleaned = line.strip()
            if not cleaned:
                continue
            if (
                _EMAIL_RE.search(cleaned)
                or _PHONE_RE.search(cleaned)
                or _URL_RE.search(cleaned)
            ):
                continue
            words = cleaned.split()
            if 2 <= len(words) <= 4 and all(
                re.match(r"^[A-Za-z\'\-\.]+$", w) for w in words
            ):
                return cleaned
        return None
