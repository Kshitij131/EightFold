"""
Notes Loader — loads recruiter notes from a plain text file.
"""

from __future__ import annotations

from models.source_result import SourceResult
from pipeline.ingest.base_loader import BaseLoader


class NotesLoader(BaseLoader):
    """Load raw text from a recruiter notes file."""

    def __init__(self):
        super().__init__(source_name="recruiter_notes")

    def load(self, path: str = "", **kwargs) -> SourceResult:
        """Read a plain text notes file."""
        # Pre-flight
        fail = self.pre_flight_check(path, expected_extensions=[".txt", ".md"])
        if fail:
            return fail

        warnings: list[str] = []

        try:
            with open(path, "r", encoding="utf-8") as f:
                text = f.read()
        except UnicodeDecodeError:
            try:
                with open(path, "r", encoding="latin-1") as f:
                    text = f.read()
                warnings.append("Notes file decoded with Latin-1 fallback.")
            except Exception as exc:
                return SourceResult.fail(
                    source_name=self.source_name,
                    error=f"Could not read notes file: {exc}",
                )
        except OSError as exc:
            return SourceResult.fail(
                source_name=self.source_name,
                error=f"Could not read notes file: {exc}",
            )

        if not text.strip():
            return SourceResult.fail(
                source_name=self.source_name,
                error="Notes file is empty.",
            )

        return SourceResult.ok(
            source_name=self.source_name,
            data={"raw_text": text},
            warnings=warnings,
        )
