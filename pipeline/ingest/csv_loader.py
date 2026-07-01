"""
CSV Loader — reads a recruiter CSV file into raw row dicts.

Handles:
- UTF-8 with Latin-1 fallback on decode errors.
- Row-by-row parsing; malformed rows are skipped with warnings.
- Empty files and wrong extensions caught by pre-flight check.
"""

from __future__ import annotations

import csv
import io
from typing import Any

from models.source_result import SourceResult
from pipeline.ingest.base_loader import BaseLoader


class CsvLoader(BaseLoader):
    """Load a recruiter CSV and return raw row dicts."""

    def __init__(self):
        super().__init__(source_name="csv")

    def load(self, path: str, **kwargs) -> SourceResult:
        # Pre-flight
        fail = self.pre_flight_check(path, expected_extensions=[".csv"])
        if fail:
            return fail

        warnings: list[str] = []
        rows: list[dict[str, Any]] = []

        # Read raw bytes so we can try encodings
        try:
            with open(path, "rb") as fh:
                raw = fh.read()
        except OSError as exc:
            return SourceResult.fail(
                source_name=self.source_name,
                error=f"Could not read file: {exc}",
            )

        # Try UTF-8 first, fall back to Latin-1
        text: str | None = None
        for encoding in ("utf-8", "latin-1"):
            try:
                text = raw.decode(encoding)
                if encoding != "utf-8":
                    warnings.append(
                        f"File decoded with {encoding} fallback (not UTF-8)."
                    )
                break
            except UnicodeDecodeError:
                continue

        if text is None:
            return SourceResult.fail(
                source_name=self.source_name,
                error="Could not decode CSV with UTF-8 or Latin-1.",
            )

        # Parse rows
        reader = csv.DictReader(io.StringIO(text))
        for idx, row in enumerate(
            reader, start=2
        ):  # 2 = first data row (1-indexed header)
            try:
                # Skip rows that are entirely empty
                if all(v is None or str(v).strip() == "" for v in row.values()):
                    warnings.append(f"Row {idx}: skipped (entirely empty).")
                    continue
                rows.append(
                    {
                        k: (v.strip() if isinstance(v, str) else v)
                        for k, v in row.items()
                    }
                )
            except Exception as exc:
                warnings.append(f"Row {idx}: skipped ({exc}).")

        if not rows:
            return SourceResult.fail(
                source_name=self.source_name,
                error="CSV contained no usable data rows.",
                warnings=warnings,
            )

        # For this pipeline we process the first candidate row.
        # (Batch mode would iterate over rows.)
        return SourceResult.ok(
            source_name=self.source_name,
            data={"row": rows[0], "all_rows": rows, "total_rows": len(rows)},
            warnings=warnings,
        )
