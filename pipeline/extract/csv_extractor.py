"""
CSV Extractor — maps raw CSV row dict to the canonical source record shape.

Only populates fields that the CSV actually provides.  Missing columns
become null / empty arrays with no guessing.
"""

from __future__ import annotations

from models.canonical_schema import empty_source_record
from models.source_result import SourceResult
from pipeline.normalize.email_normalizer import normalize_emails
from pipeline.normalize.location_normalizer import normalize_location
from pipeline.normalize.name_normalizer import normalize_name
from pipeline.normalize.phone_normalizer import normalize_phone


class CsvExtractor:
    """Extract canonical source record from a CSV row."""

    SOURCE = "csv"

    def extract(self, source_result: SourceResult) -> SourceResult:
        """Transform a loaded CSV SourceResult into a canonical source record."""
        if not source_result.success or not source_result.data:
            return source_result

        row: dict = source_result.data.get("row", {})
        warnings: list[str] = list(source_result.warnings)
        record = empty_source_record()

        # --- full_name ---
        raw_name = row.get("name", "").strip()
        if raw_name:
            name_result = normalize_name(raw_name, source=self.SOURCE)
            record["full_name"] = name_result.value
            if name_result.warnings:
                warnings.extend(name_result.warnings)

        # --- emails ---
        raw_email = row.get("email", "").strip()
        if raw_email:
            email_results = normalize_emails([raw_email], source=self.SOURCE)
            record["emails"] = [r.value for r in email_results if r.success]
            for r in email_results:
                warnings.extend(r.warnings)

        # --- phones ---
        raw_phone = row.get("phone", "").strip()
        if raw_phone:
            phone_result = normalize_phone(raw_phone, source=self.SOURCE)
            if phone_result.success and phone_result.value:
                record["phones"] = [phone_result.value]
            warnings.extend(phone_result.warnings)

        # --- headline (from title column) ---
        raw_title = row.get("title", "").strip()
        if raw_title:
            record["headline"] = raw_title

        # --- experience (partial, from current_company + title) ---
        raw_company = row.get("current_company", "").strip()
        if raw_company or raw_title:
            experience_entry = {
                "company": raw_company or None,
                "title": raw_title or None,
                "start": None,
                "end": None,
                "summary": None,
            }
            record["experience"] = [experience_entry]

        # --- location ---
        raw_location = row.get("location", "").strip()
        if raw_location:
            loc_result = normalize_location(raw_location, source=self.SOURCE)
            if loc_result.success:
                record["location"] = loc_result.value
            warnings.extend(loc_result.warnings)

        return SourceResult.ok(
            source_name=self.SOURCE,
            data=record,
            warnings=warnings,
        )
