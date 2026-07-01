"""
Tests for merge, conflict resolution, and confidence engine.
"""

import pytest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pipeline.merge.conflict_resolver import (
    resolve_by_priority,
    merge_all_values,
    resolve_name_conflict,
    merge_skills,
    merge_experience,
    merge_education,
)
from pipeline.merge.confidence_engine import (
    compute_field_confidence,
    compute_overall_confidence,
    compute_skill_confidence,
)
from pipeline.merge.merger import merge_sources


# ======================================================================
# Conflict Resolver Tests
# ======================================================================

class TestConflictResolver:
    def test_name_conflict_fuzzy_group(self):
        """Name typo should resolve via fuzzy grouping."""
        values = {
            "csv": "John Doe",
            "resume": "John Doe",
            "github": "Jon Doe",  # typo
        }
        name, source, conflict, alternates = resolve_name_conflict(values)
        assert name == "John Doe"  # Largest group wins
        assert source == "resume"  # Resume has highest priority

    def test_name_no_conflict(self):
        values = {"csv": "John Doe"}
        name, source, conflict, alternates = resolve_name_conflict(values)
        assert name == "John Doe"
        assert not conflict
        assert alternates == []

    def test_emails_merge_all(self):
        values = {
            "csv": ["john@example.com"],
            "resume": ["john@example.com", "john.doe@gmail.com"],
        }
        merged, sources, conflict = merge_all_values("emails", values)
        assert "john@example.com" in merged
        assert "john.doe@gmail.com" in merged
        assert len(merged) == 2  # Deduped

    def test_skills_merge_all_sources(self):
        values = {
            "csv": [
                {"name": "Python", "confidence": 0.85, "sources": ["csv"]},
            ],
            "resume": [
                {"name": "Python", "confidence": 0.90, "sources": ["resume"]},
                {"name": "JavaScript", "confidence": 0.85, "sources": ["resume"]},
            ],
        }
        merged, conflict = merge_skills(values)
        assert len(merged) == 2  # Python (merged) + JavaScript
        python_skill = next(s for s in merged if s["name"] == "Python")
        assert "csv" in python_skill["sources"]
        assert "resume" in python_skill["sources"]

    def test_source_priority_headline(self):
        values = {
            "csv": "Engineer",
            "resume": "Senior Software Engineer",
            "github": "Code Enthusiast",
        }
        chosen, source, conflict = resolve_by_priority("headline", values)
        assert chosen == "Senior Software Engineer"
        assert source == "resume"
        assert conflict  # Multiple different values

    def test_experience_merge(self):
        values = {
            "csv": [{"company": "Acme", "title": "Engineer", "start": None, "end": None, "summary": None}],
            "resume": [
                {"company": "Acme Corp", "title": "Senior Engineer", "start": "2020-01", "end": None, "summary": "Led team"},
                {"company": "OldCo", "title": "Developer", "start": "2018-01", "end": "2019-12", "summary": None},
            ],
        }
        merged, primary, conflict = merge_experience(values)
        assert primary == "resume"  # Resume has higher priority
        assert len(merged) >= 2  # Should include entries from both


# ======================================================================
# Confidence Engine Tests
# ======================================================================

class TestConfidenceEngine:
    def test_basic_confidence(self):
        conf = compute_field_confidence(
            source="csv",
            method="structured_field",
            num_sources_agree=1,
            total_sources=1,
            has_conflict=False,
        )
        assert conf == 0.85  # csv=0.85 * structured=1.0 * agreement=1.0 * no_conflict=1.0

    def test_multi_source_agreement(self):
        conf = compute_field_confidence(
            source="csv",
            method="structured_field",
            num_sources_agree=3,
            total_sources=4,
            has_conflict=False,
        )
        # agreement = 0.70 + (0.30 * 3/4) = 0.925
        # conf = 0.85 * 1.0 * 0.925 * 1.0 = 0.78625
        assert 0.78 <= conf <= 0.80

    def test_conflict_penalty(self):
        conf_no_conflict = compute_field_confidence(
            source="csv", method="structured_field",
            num_sources_agree=1, total_sources=2, has_conflict=False,
        )
        conf_conflict = compute_field_confidence(
            source="csv", method="structured_field",
            num_sources_agree=1, total_sources=2, has_conflict=True,
        )
        assert conf_conflict < conf_no_conflict
        assert conf_conflict == pytest.approx(conf_no_conflict * 0.80, abs=0.01)

    def test_overall_confidence(self):
        field_confs = {
            "full_name": 0.90,
            "emails": 0.85,
            "phones": 0.80,
            "skills": 0.75,
            "experience": 0.70,
            "education": 0.65,
        }
        overall = compute_overall_confidence(field_confs)
        assert 0.0 < overall < 1.0
        # Weighted average should be between min and max
        assert overall >= 0.65
        assert overall <= 0.90

    def test_overall_confidence_empty(self):
        assert compute_overall_confidence({}) == 0.0

    def test_skill_confidence_multi_source_boost(self):
        single = compute_skill_confidence("csv", "dict_lookup", source_count=1, total_sources=1)
        multi = compute_skill_confidence("csv", "dict_lookup", source_count=3, total_sources=3)
        assert multi > single  # Multi-source should boost


# ======================================================================
# Full Merger Tests
# ======================================================================

class TestMerger:
    def test_single_source_merge(self):
        sources = {
            "csv": {
                "full_name": "John Doe",
                "emails": ["john@example.com"],
                "phones": ["+15551234567"],
                "location": {"city": "SF", "region": "CA", "country": "US"},
                "links": {"linkedin": None, "github": None, "portfolio": None, "other": []},
                "headline": "Engineer",
                "years_experience": None,
                "skills": [],
                "experience": [{"company": "Acme", "title": "Engineer", "start": None, "end": None, "summary": None}],
                "education": [],
            }
        }
        merged = merge_sources(sources)
        assert merged["full_name"] == "John Doe"
        assert merged["emails"] == ["john@example.com"]
        assert merged["candidate_id"] is not None
        assert merged["overall_confidence"] > 0
        assert len(merged["provenance"]) > 0

    def test_multi_source_merge(self):
        sources = {
            "csv": {
                "full_name": "John Doe",
                "emails": ["john@example.com"],
                "phones": ["+15551234567"],
                "location": {"city": "SF", "region": "CA", "country": "US"},
                "links": {"linkedin": None, "github": None, "portfolio": None, "other": []},
                "headline": "Engineer",
                "years_experience": None,
                "skills": [{"name": "Python", "confidence": 0.85, "sources": ["csv"]}],
                "experience": [],
                "education": [],
            },
            "github": {
                "full_name": "John Doe",
                "emails": [],
                "phones": [],
                "location": {"city": None, "region": None, "country": None},
                "links": {"linkedin": None, "github": "https://github.com/johndoe", "portfolio": None, "other": []},
                "headline": "Code builder",
                "years_experience": None,
                "skills": [{"name": "JavaScript", "confidence": 0.70, "sources": ["github"]}],
                "experience": [],
                "education": [],
            },
        }
        merged = merge_sources(sources)
        assert merged["full_name"] == "John Doe"
        assert "john@example.com" in merged["emails"]
        assert merged["links"]["github"] == "https://github.com/johndoe"
        # Skills from both sources should be merged
        skill_names = [s["name"] for s in merged["skills"]]
        assert "Python" in skill_names
        assert "JavaScript" in skill_names

    def test_empty_sources(self):
        merged = merge_sources({})
        assert merged["candidate_id"] is not None
        assert merged["full_name"] is None
        assert merged["emails"] == []

    def test_provenance_tracked(self):
        sources = {
            "csv": {
                "full_name": "Test User",
                "emails": ["test@example.com"],
                "phones": [],
                "location": {"city": None, "region": None, "country": None},
                "links": {"linkedin": None, "github": None, "portfolio": None, "other": []},
                "headline": None,
                "years_experience": None,
                "skills": [],
                "experience": [],
                "education": [],
            }
        }
        merged = merge_sources(sources)
        provenance_fields = [p["field"] for p in merged["provenance"]]
        assert "full_name" in provenance_fields
        assert "emails" in provenance_fields
        # Every provenance entry should have source, method, confidence
        for p in merged["provenance"]:
            assert "source" in p
            assert "method" in p
            assert "confidence" in p
