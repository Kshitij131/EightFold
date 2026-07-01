"""
Tests for projection layer: config validation, path resolution, projector.
"""

import pytest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pipeline.project.config_validator import validate_config, ConfigValidationError
from pipeline.project.path_resolver import resolve_path, MISSING
from pipeline.project.projector import project, ProjectionError


# ======================================================================
# Path Resolver Tests
# ======================================================================

class TestPathResolver:
    @pytest.fixture
    def sample_data(self):
        return {
            "full_name": "John Doe",
            "emails": ["john@example.com", "john.doe@gmail.com"],
            "phones": ["+15551234567"],
            "location": {"city": "San Francisco", "region": "CA", "country": "US"},
            "links": {"github": "https://github.com/johndoe", "portfolio": None},
            "skills": [
                {"name": "Python", "confidence": 0.9},
                {"name": "JavaScript", "confidence": 0.85},
            ],
            "experience": [
                {"company": "Acme", "title": "Engineer", "summary": "Built things"},
            ],
        }

    def test_simple_path(self, sample_data):
        assert resolve_path(sample_data, "full_name") == "John Doe"

    def test_nested_path(self, sample_data):
        assert resolve_path(sample_data, "location.country") == "US"

    def test_array_index(self, sample_data):
        assert resolve_path(sample_data, "emails[0]") == "john@example.com"

    def test_array_index_second(self, sample_data):
        assert resolve_path(sample_data, "emails[1]") == "john.doe@gmail.com"

    def test_array_map(self, sample_data):
        result = resolve_path(sample_data, "skills[].name")
        assert result == ["Python", "JavaScript"]

    def test_nested_array_index(self, sample_data):
        assert resolve_path(sample_data, "experience[0].summary") == "Built things"

    def test_missing_key(self, sample_data):
        assert resolve_path(sample_data, "nonexistent") is MISSING

    def test_out_of_bounds_index(self, sample_data):
        assert resolve_path(sample_data, "emails[99]") is MISSING

    def test_empty_array_map(self):
        data = {"skills": []}
        result = resolve_path(data, "skills[].name")
        assert result == []

    def test_empty_path(self, sample_data):
        assert resolve_path(sample_data, "") is MISSING

    def test_nested_missing(self, sample_data):
        assert resolve_path(sample_data, "location.zipcode") is MISSING


# ======================================================================
# Config Validator Tests
# ======================================================================

class TestConfigValidator:
    def test_valid_config(self):
        config = {
            "fields": [
                {"path": "full_name", "type": "string"},
                {"path": "emails", "type": "string[]"},
            ],
            "on_missing": "null",
        }
        errors = validate_config(config)
        assert errors == []

    def test_missing_fields_key(self):
        errors = validate_config({})
        assert any("fields" in e for e in errors)

    def test_empty_fields_list(self):
        errors = validate_config({"fields": []})
        assert any("empty" in e.lower() for e in errors)

    def test_invalid_type(self):
        config = {"fields": [{"path": "x", "type": "invalid_type"}]}
        errors = validate_config(config)
        assert len(errors) > 0

    def test_missing_path(self):
        config = {"fields": [{"type": "string"}]}
        errors = validate_config(config)
        assert any("path" in e for e in errors)

    def test_invalid_on_missing(self):
        config = {"fields": [{"path": "x"}], "on_missing": "crash"}
        errors = validate_config(config)
        assert any("on_missing" in e for e in errors)


# ======================================================================
# Projector Tests
# ======================================================================

class TestProjector:
    @pytest.fixture
    def canonical(self):
        return {
            "candidate_id": "abc123",
            "full_name": "John Doe",
            "emails": ["john@example.com"],
            "phones": ["+15551234567"],
            "location": {"city": "SF", "region": "CA", "country": "US"},
            "links": {"github": "https://github.com/johndoe", "linkedin": None, "portfolio": None, "other": []},
            "headline": "Senior Engineer",
            "years_experience": 8,
            "skills": [
                {"name": "Python", "confidence": 0.9, "sources": ["resume"]},
                {"name": "JavaScript", "confidence": 0.85, "sources": ["github"]},
            ],
            "experience": [
                {"company": "Acme", "title": "Engineer", "start": "2020-01", "end": None, "summary": "Built things"},
            ],
            "education": [],
            "provenance": [{"field": "full_name", "source": "csv", "method": "structured_field", "confidence": 0.85}],
            "overall_confidence": 0.85,
        }

    def test_simple_projection(self, canonical):
        config = {
            "fields": [
                {"path": "full_name", "type": "string"},
            ],
            "on_missing": "null",
        }
        result = project(canonical, config)
        assert result["full_name"] == "John Doe"

    def test_remapped_field(self, canonical):
        config = {
            "fields": [
                {"path": "primary_email", "from": "emails[0]", "type": "string"},
            ],
            "on_missing": "null",
        }
        result = project(canonical, config)
        assert result["primary_email"] == "john@example.com"

    def test_array_map_projection(self, canonical):
        config = {
            "fields": [
                {"path": "skill_names", "from": "skills[].name", "type": "string[]"},
            ],
            "on_missing": "null",
        }
        result = project(canonical, config)
        assert result["skill_names"] == ["Python", "JavaScript"]

    def test_on_missing_null(self, canonical):
        config = {
            "fields": [
                {"path": "missing_field", "from": "nonexistent", "type": "string"},
            ],
            "on_missing": "null",
        }
        result = project(canonical, config)
        assert "missing_field" in result
        assert result["missing_field"] is None

    def test_on_missing_omit(self, canonical):
        config = {
            "fields": [
                {"path": "missing_field", "from": "nonexistent", "type": "string"},
            ],
            "on_missing": "omit",
        }
        result = project(canonical, config)
        assert "missing_field" not in result

    def test_on_missing_error_required(self, canonical):
        config = {
            "fields": [
                {"path": "missing_field", "from": "nonexistent", "type": "string", "required": True},
            ],
            "on_missing": "error",
        }
        with pytest.raises(ProjectionError):
            project(canonical, config)

    def test_default_value(self, canonical):
        config = {
            "fields": [
                {"path": "country", "from": "location.nonexistent", "type": "string", "default": "US"},
            ],
            "on_missing": "null",
        }
        result = project(canonical, config)
        assert result["country"] == "US"

    def test_include_confidence(self, canonical):
        config = {
            "fields": [{"path": "full_name", "type": "string"}],
            "include_confidence": True,
            "on_missing": "null",
        }
        result = project(canonical, config)
        assert "overall_confidence" in result
        assert result["overall_confidence"] == 0.85

    def test_include_provenance(self, canonical):
        config = {
            "fields": [{"path": "full_name", "type": "string"}],
            "include_provenance": True,
            "on_missing": "null",
        }
        result = project(canonical, config)
        assert "provenance" in result
        assert len(result["provenance"]) > 0

    def test_invalid_config_raises(self, canonical):
        config = {}  # Missing fields
        with pytest.raises(ConfigValidationError):
            project(canonical, config)

    def test_nested_output_key(self, canonical):
        config = {
            "fields": [
                {"path": "loc.city", "from": "location.city", "type": "string"},
            ],
            "on_missing": "null",
        }
        result = project(canonical, config)
        assert result["loc"]["city"] == "SF"

    def test_normalize_e164(self, canonical):
        config = {
            "fields": [
                {"path": "phone", "from": "phones[0]", "type": "string", "normalize": "E164"},
            ],
            "on_missing": "null",
        }
        result = project(canonical, config)
        assert result["phone"].startswith("+")
