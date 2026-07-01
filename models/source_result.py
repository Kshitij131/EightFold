"""
SourceResult — the envelope every source loader/extractor returns.

A SourceResult wraps either the successfully extracted data dict or an
error description.  The pipeline never crashes on a bad source — it
captures the failure here and continues with remaining sources.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Optional


@dataclass
class SourceResult:
    """Result of loading / extracting a single source."""

    source_name: str
    success: bool
    data: Optional[dict[str, Any]] = None
    error: Optional[str] = None
    warnings: list[str] = field(default_factory=list)

    # ----- convenience factories -----

    @classmethod
    def ok(
        cls,
        source_name: str,
        data: dict[str, Any],
        warnings: list[str] | None = None,
    ) -> SourceResult:
        """Create a successful SourceResult."""
        return cls(
            source_name=source_name,
            success=True,
            data=data,
            warnings=warnings or [],
        )

    @classmethod
    def fail(
        cls,
        source_name: str,
        error: str,
        warnings: list[str] | None = None,
    ) -> SourceResult:
        """Create a failed SourceResult."""
        return cls(
            source_name=source_name,
            success=False,
            data=None,
            error=error,
            warnings=warnings or [],
        )

    def to_dict(self) -> dict:
        """Serialize to a plain dict for JSON output."""
        if self.success:
            result = {
                "source": self.source_name,
                "status": "success",
                "data": self.data,
            }
        else:
            result = {
                "source": self.source_name,
                "status": "failed",
                "error": self.error,
            }
        if self.warnings:
            result["warnings"] = self.warnings
        return result
