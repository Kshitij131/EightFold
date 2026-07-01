"""
BaseLoader — abstract base for all source loaders.

Every loader must implement `load()` and return a `SourceResult`.
The shared `pre_flight_check()` validates file existence, extension,
and non-zero size before any loader-specific logic runs.
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from typing import Optional

from models.source_result import SourceResult


class BaseLoader(ABC):
    """Abstract base class for source loaders."""

    def __init__(self, source_name: str):
        self.source_name = source_name

    @abstractmethod
    def load(self, **kwargs) -> SourceResult:
        """Load the source and return a SourceResult."""
        ...

    def pre_flight_check(
        self,
        path: str,
        expected_extensions: Optional[list[str]] = None,
    ) -> Optional[SourceResult]:
        """Validate a file path before attempting to read it.

        Returns None if the file passes all checks.
        Returns a failed SourceResult if any check fails.
        """
        # Check if path is provided
        if not path:
            return SourceResult.fail(
                source_name=self.source_name,
                error="No file path provided.",
            )

        # Check if file exists
        if not os.path.exists(path):
            return SourceResult.fail(
                source_name=self.source_name,
                error=f"File not found: {path}",
            )

        # Check if it's a file (not a directory)
        if not os.path.isfile(path):
            return SourceResult.fail(
                source_name=self.source_name,
                error=f"Path is not a file: {path}",
            )

        # Check for zero-byte file
        if os.path.getsize(path) == 0:
            return SourceResult.fail(
                source_name=self.source_name,
                error=f"File is empty (zero bytes): {path}",
            )

        # Check file extension
        if expected_extensions:
            _, ext = os.path.splitext(path)
            ext_lower = ext.lower()
            if ext_lower not in [e.lower() for e in expected_extensions]:
                return SourceResult.fail(
                    source_name=self.source_name,
                    error=(
                        f"Wrong file extension '{ext}' for {self.source_name}. "
                        f"Expected one of: {expected_extensions}"
                    ),
                )

        # All checks passed
        return None
