"""
End-to-end pipeline tests.

Tests the full pipeline from CLI args through to final JSON output.
"""

import json
import os
import sys
import pytest
from unittest.mock import patch
from argparse import Namespace

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from main import execute_pipeline
from rich.console import Console


PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class TestPipelineE2E:
    """End-to-end pipeline tests."""

    def _args(self, **kwargs) -> Namespace:
        """Create an args namespace with defaults."""
        defaults = {
            "csv": None,
            "resume": None,
            "github": None,
            "notes": None,
            "config": None,
            "output": None,
            "quiet": True,
            "verbose": False,
        }
        defaults.update(kwargs)
        return Namespace(**defaults)

    def test_csv_only_default_config(self):
        """Full pipeline with CSV source and default config."""
        args = self._args(
            csv=os.path.join(PROJECT_ROOT, "data", "sample_candidate.csv"),
            notes=os.path.join(PROJECT_ROOT, "data", "sample_notes.txt"),
        )
        output, _ = execute_pipeline(args, Console(quiet=True))

        # Check all top-level keys exist
        assert "csv" in output
        assert "resume" in output
        assert "github" in output
        assert "notes" in output
        assert "merged" in output
        assert "projected" in output
        assert "pipeline_meta" in output

        # CSV succeeded
        assert "csv" in output["pipeline_meta"]["sources_succeeded"]

        # Merged record has data
        assert output["merged"]["full_name"] is not None
        assert len(output["merged"]["emails"]) > 0

        # Provenance exists
        assert len(output["merged"]["provenance"]) > 0

        # Overall confidence is set
        assert output["merged"]["overall_confidence"] > 0

    def test_csv_custom_config(self):
        """Full pipeline with CSV and custom config."""
        args = self._args(
            csv=os.path.join(PROJECT_ROOT, "data", "sample_candidate.csv"),
            notes=os.path.join(PROJECT_ROOT, "data", "sample_notes.txt"),
            config=os.path.join(PROJECT_ROOT, "configs", "custom_schema.json"),
        )
        output, _ = execute_pipeline(args, Console(quiet=True))

        # Custom config remaps fields
        assert "primary_email" in output["projected"]
        assert "top_skill" in output["projected"]
        assert output["projected"]["primary_email"] == "john.doe@example.com"

    def test_csv_plus_notes(self):
        """Pipeline with CSV and recruiter notes."""
        args = self._args(
            csv=os.path.join(PROJECT_ROOT, "data", "sample_candidate.csv"),
            notes=os.path.join(PROJECT_ROOT, "data", "sample_notes.txt"),
        )
        output, _ = execute_pipeline(args, Console(quiet=True))

        assert "csv" in output["pipeline_meta"]["sources_succeeded"]
        assert "recruiter_notes" in output["pipeline_meta"]["sources_succeeded"]
        assert output["merged"]["full_name"] is not None

    def test_missing_optional_source(self):
        """Pipeline continues when an optional source file is missing."""
        args = self._args(
            csv=os.path.join(PROJECT_ROOT, "data", "sample_candidate.csv"),
            notes=os.path.join(PROJECT_ROOT, "data", "sample_notes.txt"),
            resume="/nonexistent/file.pdf",
        )
        output, _ = execute_pipeline(args, Console(quiet=True))

        # CSV should still succeed
        assert "csv" in output["pipeline_meta"]["sources_succeeded"]
        # Resume should be in failed
        failed_sources = [f["source"] for f in output["pipeline_meta"]["sources_failed"]]
        assert "resume" in failed_sources
        # Pipeline still produced output
        assert output["merged"]["full_name"] is not None

    def test_not_provided_sources_marked(self):
        """Sources not provided on CLI should be marked as not_provided."""
        args = self._args(
            csv=os.path.join(PROJECT_ROOT, "data", "sample_candidate.csv"),
            notes=os.path.join(PROJECT_ROOT, "data", "sample_notes.txt"),
        )
        output, _ = execute_pipeline(args, Console(quiet=True))

        assert output["resume"]["status"] == "not_provided"
        assert output["github"]["status"] == "not_provided"

    def test_output_is_valid_json(self):
        """Full output should be serializable to valid JSON."""
        args = self._args(
            csv=os.path.join(PROJECT_ROOT, "data", "sample_candidate.csv"),
            notes=os.path.join(PROJECT_ROOT, "data", "sample_notes.txt"),
        )
        output, _ = execute_pipeline(args, Console(quiet=True))

        # Should not raise
        json_str = json.dumps(output, indent=2, default=str)
        parsed = json.loads(json_str)
        assert isinstance(parsed, dict)

    def test_pipeline_meta_completeness(self):
        """pipeline_meta should have all expected fields."""
        args = self._args(
            csv=os.path.join(PROJECT_ROOT, "data", "sample_candidate.csv"),
            notes=os.path.join(PROJECT_ROOT, "data", "sample_notes.txt"),
        )
        output, _ = execute_pipeline(args, Console(quiet=True))
        meta = output["pipeline_meta"]

        assert "sources_succeeded" in meta
        assert "sources_failed" in meta
        assert "total_sources_provided" in meta
        assert "config_used" in meta
        assert "warnings" in meta
        assert "elapsed_seconds" in meta
        assert meta["total_sources_provided"] == 2

    def test_missing_unstructured_source(self):
        """Pipeline should fail if no unstructured source is provided."""
        from main import main
        with patch("sys.argv", ["main.py", "--csv", "data/sample_candidate.csv"]):
            with pytest.raises(SystemExit):
                main()

