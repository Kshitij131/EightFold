"""
LLM Extractor — shared Gemini Flash wrapper for structured extraction.

Features:
- Uses temperature=0 for deterministic output.
- Fixed prompt template targeting canonical schema fields.
- JSON validation on output.
- Single retry on invalid JSON.
- API key from GEMINI_API_KEY environment variable.
- Graceful fallback when API key is missing.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any, Optional

from google import genai
from google.genai import types
from google.genai.errors import APIError
from pydantic import ValidationError

from models.pydantic_schema import CandidateProfile

_EXTRACTION_PROMPT = """You are a data extraction assistant. Extract structured candidate information from the following recruiter notes.

Important instructions:
1. Missing values MUST strictly be `null` or `[]`.
2. Do not invent data.
3. For skills, experience, and education, include exact quotes from the recruiter notes in the `evidence_snippet` field.

Recruiter Notes:
---
{notes_text}
---
"""


def extract_with_llm(
    text: str,
    max_retries: int = 1,
) -> tuple[Optional[dict[str, Any]], list[str]]:
    """Extract structured data from text using Gemini Flash.

    Args:
        text: The raw recruiter notes text.
        max_retries: Number of retries on invalid JSON output.

    Returns:
        Tuple of (extracted_dict or None, warnings).
    """
    warnings: list[str] = []

    api_key = os.environ.get("GEMINI_API_KEY", "")
    if not api_key:
        warnings.append(
            "GEMINI_API_KEY not set. Falling back to regex-based notes extraction."
        )
        return _fallback_extract(text, warnings)

    try:
        from google import genai
    except ImportError:
        warnings.append(
            "google-genai package not installed. "
            "Falling back to regex-based notes extraction."
        )
        return _fallback_extract(text, warnings)

    # Configure Gemini Client
    client = genai.Client()

    prompt = _EXTRACTION_PROMPT.format(notes_text=text)

    config = types.GenerateContentConfig(
        temperature=0.0,
        response_mime_type="application/json",
        response_schema=CandidateProfile,
    )

    for attempt in range(max_retries + 1):
        try:
            response = client.models.generate_content(
                model="gemini-3.1-flash-lite",
                contents=prompt,
                config=config,
            )

            if not response.text:
                warnings.append(f"LLM attempt {attempt + 1}: Empty response.")
                continue

            raw_output = response.text.strip()

            try:
                data = json.loads(raw_output)
                # Validation using Pydantic
                profile = CandidateProfile.model_validate(data)

                # Transform the Pydantic dict to match the expected format for llm_extractor
                # llm_extractor is used for recruiter notes, which doesn't use all the exact keys as PDF,
                # but we will align it to output the correct dict.
                result_dict = profile.model_dump()
                # The _fallback_extract function returns a dictionary with keys:
                # full_name, emails, phones, headline, years_experience, skills, location (string),
                # experience, education, linkedin_url, github_url.
                # Let's map Location to a string for backwards compatibility with recruiter notes output if needed,
                # actually, pipeline handles either location dict or string.
                # However, skills in llm_extractor are traditionally strings. Let's convert Skill objects to strings
                # to maintain backward compatibility with `pipeline/extract/notes_extractor.py` and `merger`.
                # BUT wait, we want evidence_snippets to be preserved in the skills array for merge_skills!
                # So we will leave it as dicts {"name": ..., "evidence_snippet": ...} just like pdf_extractor.

                # Note: notes_extractor.py expects location to be a string or handles it.
                return result_dict, warnings

            except json.JSONDecodeError as e:
                warnings.append(
                    f"LLM validation failed (JSON decode error) attempt {attempt + 1}: {e}"
                )
            except ValidationError as e:
                warnings.append(
                    f"LLM validation failed (Pydantic schema mismatch) attempt {attempt + 1}: {e}"
                )

        except APIError as exc:
            warnings.append(
                f"LLM extraction failed (API error) attempt {attempt + 1}: {exc}"
            )

    warnings.append("All LLM attempts failed. Falling back to regex extraction.")
    return _fallback_extract(text, warnings)


def _fallback_extract(
    text: str,
    warnings: list[str],
) -> tuple[Optional[dict[str, Any]], list[str]]:
    """Simple regex-based extraction when LLM is unavailable."""
    from pipeline.normalize.email_normalizer import normalize_email
    from pipeline.normalize.phone_normalizer import normalize_phone

    result: dict[str, Any] = {
        "full_name": None,
        "emails": [],
        "phones": [],
        "headline": None,
        "years_experience": None,
        "skills": [],
        "location": None,
        "experience": [],
        "education": [],
        "linkedin_url": None,
        "github_url": None,
    }

    # Extract emails
    emails = re.findall(r"[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}", text)
    for e in emails:
        r = normalize_email(e, source="recruiter_notes")
        if r.success and r.value not in result["emails"]:
            result["emails"].append(r.value)

    # Extract phones
    phones = re.findall(
        r"(?:\+?\d{1,3}[\s\-.]?)?(?:\(?\d{2,4}\)?[\s\-.]?)?\d{3,4}[\s\-.]?\d{3,4}",
        text,
    )
    for p in phones:
        p_clean = p.strip()
        if len(re.sub(r"\D", "", p_clean)) >= 7:
            r = normalize_phone(p_clean, source="recruiter_notes")
            if r.success and r.value and r.value not in result["phones"]:
                result["phones"].append(r.value)

    # Extract years of experience
    ye_match = re.search(
        r"(\d{1,2})\+?\s*(?:years?|yrs?)\s*(?:of\s*)?(?:experience)?",
        text,
        re.IGNORECASE,
    )
    if ye_match:
        result["years_experience"] = int(ye_match.group(1))

    from models.canonical_schema import CANONICAL_SKILLS, SKILL_ALIASES

    # Extract skills (look for common patterns)
    skill_patterns = re.findall(
        r"(?:skills?|technologies?|proficient\s+in|experienced?\s+(?:in|with))\s*:?\s*(.+?)(?:\.|$)",
        text,
        re.IGNORECASE,
    )
    for pattern in skill_patterns:
        skills = re.split(r"[,;/]", pattern)
        for s in skills:
            s = s.strip()
            if s and len(s) < 50:
                result["skills"].append(s)

    # Scan for canonical skills and aliases
    lower_text = text.lower()
    for alias, canonical in SKILL_ALIASES.items():
        pattern = r"\b" + re.escape(alias) + r"\b"
        if re.search(pattern, lower_text, re.IGNORECASE):
            if canonical not in result["skills"]:
                result["skills"].append(canonical)

    for skill in CANONICAL_SKILLS:
        if skill in result["skills"]:
            continue
        pattern = r"\b" + re.escape(skill) + r"\b"
        if re.search(pattern, text, re.IGNORECASE):
            result["skills"].append(skill)

    # Extract URLs
    urls = re.findall(r"https?://[^\s,)\"'<>]+", text)
    for url in urls:
        if "linkedin.com" in url.lower():
            result["linkedin_url"] = url
        elif "github.com" in url.lower():
            result["github_url"] = url

    warnings.append("Used regex fallback for notes extraction (no LLM).")
    return result, warnings
