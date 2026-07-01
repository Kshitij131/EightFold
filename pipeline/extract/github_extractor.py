"""
GitHub Extractor — maps GitHub API response to canonical source record shape.

Mapping:
- name → full_name (lower trust)
- bio → headline
- email → emails[] (often null/private)
- location → location (free text, best effort)
- blog → links.portfolio
- html_url → links.github
- repo languages → skills[] (inferred, lower confidence)
"""

from __future__ import annotations

from typing import Any

from models.canonical_schema import empty_source_record
from models.source_result import SourceResult
from pipeline.normalize.email_normalizer import normalize_email
from pipeline.normalize.location_normalizer import normalize_location
from pipeline.normalize.name_normalizer import normalize_name
from pipeline.normalize.skill_normalizer import normalize_skill


class GithubExtractor:
    """Extract canonical source record from GitHub API data."""

    SOURCE = "github"

    def extract(self, source_result: SourceResult) -> SourceResult:
        """Transform a loaded GitHub SourceResult into a canonical source record."""
        if not source_result.success or not source_result.data:
            return source_result

        profile: dict = source_result.data.get("profile", {})
        repos: list[dict] = source_result.data.get("repos", [])
        warnings: list[str] = list(source_result.warnings)
        record = empty_source_record()

        # --- full_name ---
        raw_name = (profile.get("name") or "").strip()
        if raw_name:
            name_result = normalize_name(raw_name, source=self.SOURCE)
            record["full_name"] = name_result.value
            warnings.extend(name_result.warnings)

        # --- headline (from bio) ---
        bio = (profile.get("bio") or "").strip()
        if bio:
            record["headline"] = bio

        # --- emails ---
        raw_email = (profile.get("email") or "").strip()
        if raw_email:
            email_result = normalize_email(raw_email, source=self.SOURCE)
            if email_result.success:
                record["emails"] = [email_result.value]
            warnings.extend(email_result.warnings)

        # --- location ---
        raw_location = (profile.get("location") or "").strip()
        if raw_location:
            loc_result = normalize_location(raw_location, source=self.SOURCE)
            if loc_result.success:
                record["location"] = loc_result.value
            warnings.extend(loc_result.warnings)

        # --- links ---
        github_url = (profile.get("html_url") or "").strip()
        if github_url:
            record["links"]["github"] = github_url

        blog_url = (profile.get("blog") or "").strip()
        if blog_url:
            # Ensure URL has scheme
            if not blog_url.startswith(("http://", "https://")):
                blog_url = f"https://{blog_url}"
            record["links"]["portfolio"] = blog_url

        # --- skills (from repo languages) ---
        languages = self._extract_repo_languages(repos)
        if languages:
            skill_results = []
            for lang in languages:
                result = normalize_skill(lang, source=self.SOURCE, method="inferred")
                if result.success:
                    skill_results.append(result)
                warnings.extend(result.warnings)

            # Build skill dicts
            seen_skills: set[str] = set()
            for sr in skill_results:
                name = sr.value
                lower = name.lower()
                if lower not in seen_skills:
                    seen_skills.add(lower)
                    record["skills"].append(
                        {
                            "name": name,
                            "confidence": sr.confidence
                            * 0.70,  # Lower confidence for inferred
                            "sources": [self.SOURCE],
                        }
                    )

        return SourceResult.ok(
            source_name=self.SOURCE,
            data=record,
            warnings=warnings,
        )

    @staticmethod
    def _extract_repo_languages(repos: list[dict]) -> list[str]:
        """Extract unique programming languages from repos."""
        languages: list[str] = []
        seen: set[str] = set()

        for repo in repos:
            if not isinstance(repo, dict):
                continue
            # Skip forks by default
            if repo.get("fork"):
                continue
            lang = repo.get("language")
            if lang and lang.lower() not in seen:
                seen.add(lang.lower())
                languages.append(lang)

        return languages
