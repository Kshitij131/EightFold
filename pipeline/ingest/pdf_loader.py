"""
PDF Loader — extracts raw text from a resume PDF using pdfminer.six.

Handles:
- Pre-flight check for .pdf extension and non-zero size.
- pdfminer.six text extraction.
- Returns failed SourceResult if extraction fails.
"""

from __future__ import annotations

from models.source_result import SourceResult
from pipeline.ingest.base_loader import BaseLoader

try:
    from pdfminer.high_level import extract_text
except ImportError:
    extract_text = None  # type: ignore[assignment]


class PdfLoader(BaseLoader):
    """Load raw text from a PDF file."""

    def __init__(self):
        super().__init__(source_name="resume")

    def load(self, path: str = "", **kwargs) -> SourceResult:
        """Extract text from a PDF file."""
        # Pre-flight
        fail = self.pre_flight_check(path, expected_extensions=[".pdf"])
        if fail:
            return fail

        if extract_text is None:
            return SourceResult.fail(
                source_name=self.source_name,
                error="pdfminer.six is not installed. Cannot parse PDF.",
            )

        warnings: list[str] = []

        try:
            text = extract_text(path)
        except Exception as exc:
            return SourceResult.fail(
                source_name=self.source_name,
                error=f"PDF text extraction failed: {exc}",
            )

        if not text or not text.strip():
            return SourceResult.fail(
                source_name=self.source_name,
                error="PDF produced no extractable text.",
                warnings=["The PDF may be image-based or encrypted."],
            )

        return SourceResult.ok(
            source_name=self.source_name,
            data={"raw_text": text},
            warnings=warnings,
        )
