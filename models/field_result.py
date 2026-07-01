"""
FieldResult — the atomic unit of every extracted/normalized field.

Every field operation (extraction, normalization, merge resolution) returns
a FieldResult so that downstream layers always know the value, its confidence,
where it came from, and how it was obtained.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class FieldResult:
    """Result of a single field extraction or normalization."""

    value: Any
    confidence: float
    source: str
    method: str
    success: bool
    warnings: list[str] = field(default_factory=list)

    # ----- convenience factories -----

    @classmethod
    def ok(
        cls,
        value: Any,
        confidence: float,
        source: str,
        method: str,
        warnings: list[str] | None = None,
    ) -> FieldResult:
        """Create a successful FieldResult."""
        return cls(
            value=value,
            confidence=confidence,
            source=source,
            method=method,
            success=True,
            warnings=warnings or [],
        )

    @classmethod
    def fail(
        cls,
        source: str,
        method: str,
        warning: str,
    ) -> FieldResult:
        """Create a failed FieldResult with a null value."""
        return cls(
            value=None,
            confidence=0.0,
            source=source,
            method=method,
            success=False,
            warnings=[warning],
        )

    def to_dict(self) -> dict:
        """Serialize to a plain dict for JSON output."""
        return {
            "value": self.value,
            "confidence": self.confidence,
            "source": self.source,
            "method": self.method,
            "success": self.success,
            "warnings": self.warnings,
        }
