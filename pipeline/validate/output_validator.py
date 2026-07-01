"""
Output Validator — validates canonical and projected outputs.

Checks:
- Canonical record has expected keys and types.
- Projected output fields match their declared types.
- Required fields are present and non-null.
"""

from __future__ import annotations

from typing import Any


def validate_canonical(record: dict[str, Any]) -> list[str]:
    """Validate a canonical merged record.

    Returns list of warnings/errors. Empty means valid.
    """
    warnings: list[str] = []

    expected_keys = {
        "candidate_id",
        "full_name",
        "emails",
        "phones",
        "location",
        "links",
        "headline",
        "years_experience",
        "skills",
        "experience",
        "education",
        "provenance",
        "overall_confidence",
    }

    missing = expected_keys - set(record.keys())
    if missing:
        warnings.append(f"Canonical record missing keys: {sorted(missing)}")

    # Type checks
    if "emails" in record and not isinstance(record["emails"], list):
        warnings.append("'emails' should be a list.")
    if "phones" in record and not isinstance(record["phones"], list):
        warnings.append("'phones' should be a list.")
    if "skills" in record and not isinstance(record["skills"], list):
        warnings.append("'skills' should be a list.")
    if "experience" in record and not isinstance(record["experience"], list):
        warnings.append("'experience' should be a list.")
    if "education" in record and not isinstance(record["education"], list):
        warnings.append("'education' should be a list.")
    if "provenance" in record and not isinstance(record["provenance"], list):
        warnings.append("'provenance' should be a list.")
    if "location" in record and not isinstance(record.get("location"), dict):
        warnings.append("'location' should be an object.")
    if "links" in record and not isinstance(record.get("links"), dict):
        warnings.append("'links' should be an object.")
    if "overall_confidence" in record:
        conf = record["overall_confidence"]
        if not isinstance(conf, (int, float)):
            warnings.append("'overall_confidence' should be a number.")
        elif not (0.0 <= conf <= 1.0):
            warnings.append(f"'overall_confidence' out of range: {conf}")

    return warnings


def validate_projected(
    projected: dict[str, Any],
    config: dict[str, Any],
) -> list[str]:
    """Validate projected output against the config spec.

    Returns list of warnings/errors.
    """
    warnings: list[str] = []

    fields = config.get("fields", [])

    for field_spec in fields:
        output_key = field_spec.get("path", "")
        field_type = field_spec.get("type")
        required = field_spec.get("required", False)

        # Check if key exists (handles nested keys)
        value = _get_nested(projected, output_key)

        if value is None and required:
            on_missing = field_spec.get("on_missing", config.get("on_missing", "null"))
            if on_missing != "omit":
                # Required field is null — warn but don't fail
                warnings.append(
                    f"Required field '{output_key}' is null in projected output."
                )

        # Type check
        if value is not None and field_type:
            type_ok = _check_type(value, field_type)
            if not type_ok:
                warnings.append(
                    f"Field '{output_key}' type mismatch: expected {field_type}, "
                    f"got {type(value).__name__}."
                )

    return warnings


def _get_nested(data: dict, key: str) -> Any:
    """Get a value from a dict using dotted key."""
    parts = key.split(".")
    current = data
    for part in parts:
        if isinstance(current, dict) and part in current:
            current = current[part]
        else:
            return None
    return current


def _check_type(value: Any, expected: str) -> bool:
    """Check if a value matches an expected type string."""
    if expected == "string":
        return isinstance(value, str)
    elif expected == "number":
        return isinstance(value, (int, float))
    elif expected == "boolean":
        return isinstance(value, bool)
    elif expected == "string[]":
        return isinstance(value, list) and all(isinstance(v, str) for v in value)
    elif expected == "number[]":
        return isinstance(value, list) and all(
            isinstance(v, (int, float)) for v in value
        )
    elif expected == "object":
        return isinstance(value, dict)
    elif expected == "object[]":
        return isinstance(value, list) and all(isinstance(v, dict) for v in value)
    return True
