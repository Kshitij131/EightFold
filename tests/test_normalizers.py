"""
Tests for all normalizers: name, email, phone, date, skill, location.
"""

import pytest
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from pipeline.normalize.name_normalizer import normalize_name
from pipeline.normalize.email_normalizer import normalize_email, normalize_emails, deduplicate_emails
from pipeline.normalize.phone_normalizer import normalize_phone, deduplicate_phones
from pipeline.normalize.date_normalizer import normalize_date
from pipeline.normalize.skill_normalizer import normalize_skill, normalize_skills, deduplicate_skills
from pipeline.normalize.location_normalizer import normalize_location


# ======================================================================
# Name Normalizer Tests
# ======================================================================

class TestNameNormalizer:
    def test_basic_normalization(self):
        result = normalize_name("john doe", source="test")
        assert result.success
        assert result.value == "John Doe"

    def test_extra_whitespace(self):
        result = normalize_name("  john   doe  ", source="test")
        assert result.success
        assert result.value == "John Doe"
        assert any("whitespace" in w.lower() for w in result.warnings)

    def test_already_correct(self):
        result = normalize_name("John Doe", source="test")
        assert result.success
        assert result.value == "John Doe"

    def test_empty_string(self):
        result = normalize_name("", source="test")
        assert not result.success
        assert result.value is None

    def test_whitespace_only(self):
        result = normalize_name("   ", source="test")
        assert not result.success


# ======================================================================
# Email Normalizer Tests
# ======================================================================

class TestEmailNormalizer:
    def test_basic_email(self):
        result = normalize_email("John.Doe@Example.COM", source="test")
        assert result.success
        assert result.value == "john.doe@example.com"

    def test_invalid_email(self):
        result = normalize_email("not-an-email", source="test")
        assert not result.success
        assert any("invalid" in w.lower() or "discard" in w.lower() for w in result.warnings)

    def test_empty_email(self):
        result = normalize_email("", source="test")
        assert not result.success

    def test_normalize_list(self):
        results = normalize_emails(["a@b.com", "invalid", "c@d.com"], source="test")
        assert len(results) == 3
        assert results[0].success
        assert not results[1].success
        assert results[2].success

    def test_deduplicate(self):
        emails = ["a@b.com", "A@B.COM", "c@d.com", "a@b.com"]
        result = deduplicate_emails(emails)
        assert result == ["a@b.com", "c@d.com"]


# ======================================================================
# Phone Normalizer Tests
# ======================================================================

class TestPhoneNormalizer:
    def test_us_phone_with_country_code(self):
        result = normalize_phone("+1-555-234-5678", source="test")
        assert result.success
        assert result.value.startswith("+1")

    def test_us_phone_without_country_code(self):
        result = normalize_phone("(415) 555-1234", source="test", country_hint="US")
        assert result.success
        assert result.value.startswith("+1")

    def test_indian_phone(self):
        result = normalize_phone("+91 98765 43210", source="test", country_hint="IN")
        assert result.success
        assert result.value.startswith("+91")

    def test_garbage_phone(self):
        result = normalize_phone("abc", source="test")
        assert not result.success

    def test_empty_phone(self):
        result = normalize_phone("", source="test")
        assert not result.success

    def test_deduplicate_phones(self):
        phones = ["+15551234567", "+15551234567", "+919876543210"]
        result = deduplicate_phones(phones)
        assert len(result) == 2


# ======================================================================
# Date Normalizer Tests
# ======================================================================

class TestDateNormalizer:
    def test_present(self):
        result = normalize_date("Present", source="test")
        assert result.success
        assert result.value is None  # Present → null (ongoing)

    def test_current(self):
        result = normalize_date("Current", source="test")
        assert result.success
        assert result.value is None

    def test_standard_format(self):
        result = normalize_date("January 2020", source="test")
        assert result.success
        assert result.value == "2020-01"

    def test_abbreviated_month(self):
        result = normalize_date("Jan 2020", source="test")
        assert result.success
        assert result.value == "2020-01"

    def test_quarter(self):
        result = normalize_date("Q2 2021", source="test")
        assert result.success
        assert result.value == "2021-04"

    def test_q1(self):
        result = normalize_date("Q1 2020", source="test")
        assert result.success
        assert result.value == "2020-01"

    def test_q3(self):
        result = normalize_date("Q3 2019", source="test")
        assert result.success
        assert result.value == "2019-07"

    def test_q4(self):
        result = normalize_date("Q4 2022", source="test")
        assert result.success
        assert result.value == "2022-10"

    def test_year_only(self):
        result = normalize_date("2020", source="test")
        assert result.success
        assert result.value == "2020-01"
        assert any("year-only" in w.lower() for w in result.warnings)

    def test_already_yyyy_mm(self):
        result = normalize_date("2020-06", source="test")
        assert result.success
        assert result.value == "2020-06"

    def test_empty(self):
        result = normalize_date("", source="test")
        assert not result.success

    def test_unparseable(self):
        result = normalize_date("gibberish", source="test")
        assert not result.success


# ======================================================================
# Skill Normalizer Tests
# ======================================================================

class TestSkillNormalizer:
    def test_alias_lookup(self):
        result = normalize_skill("js", source="test")
        assert result.success
        assert result.value == "JavaScript"
        assert result.method == "dict_lookup"

    def test_canonical_name_direct(self):
        result = normalize_skill("Python", source="test")
        assert result.success
        assert result.value == "Python"

    def test_case_insensitive_alias(self):
        result = normalize_skill("PYTHON", source="test")
        assert result.success
        assert result.value == "Python"

    def test_fuzzy_match(self):
        result = normalize_skill("Javascrip", source="test")  # typo
        assert result.success
        # Should fuzzy match to "JavaScript"
        assert result.value == "JavaScript"
        assert result.method == "fuzzy_match"

    def test_unknown_skill(self):
        result = normalize_skill("SomeObscureFramework", source="test")
        assert result.success
        assert result.value == "Someobscureframework"
        assert result.confidence < 1.0

    def test_empty_skill(self):
        result = normalize_skill("", source="test")
        assert not result.success

    def test_deduplicate_skills(self):
        skills = [
            {"name": "Python", "confidence": 0.9, "sources": ["csv"]},
            {"name": "Python", "confidence": 0.8, "sources": ["resume"]},
            {"name": "JavaScript", "confidence": 0.85, "sources": ["csv"]},
        ]
        result = deduplicate_skills(skills)
        assert len(result) == 2
        # Python should have merged sources
        python_skill = next(s for s in result if s["name"] == "Python")
        assert "csv" in python_skill["sources"]
        assert "resume" in python_skill["sources"]


# ======================================================================
# Location Normalizer Tests
# ======================================================================

class TestLocationNormalizer:
    def test_city_state(self):
        result = normalize_location("San Francisco, CA", source="test")
        assert result.success
        assert result.value["city"] == "San Francisco"
        assert result.value["region"] == "CA"
        assert result.value["country"] == "US"

    def test_city_state_country(self):
        result = normalize_location("New York, NY, US", source="test")
        assert result.success
        assert result.value["country"] == "US"

    def test_city_country(self):
        result = normalize_location("Bangalore, India", source="test")
        assert result.success
        assert result.value["city"] == "Bangalore"
        assert result.value["country"] == "IN"

    def test_country_only(self):
        result = normalize_location("United States", source="test")
        assert result.success
        assert result.value["country"] == "US"

    def test_remote(self):
        result = normalize_location("Remote", source="test")
        assert result.success
        assert result.value["city"] is None

    def test_empty(self):
        result = normalize_location("", source="test")
        assert not result.success

    def test_uk(self):
        result = normalize_location("London, UK", source="test")
        assert result.success
        assert result.value["country"] == "GB"
