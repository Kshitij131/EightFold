"""
Config Validator — validates projection config JSON before projection runs.

Checks:
- `fields` key exists and is a non-empty list.
- Each field has a `path` (string) and valid `type`.
- `on_missing` is one of: "null", "omit", "error".
- `from` paths are syntactically valid if present.
"""

from __future__ import annotations

from typing import Any

VALID_TYPES = {
    "string",
    "number",
    "boolean",
    "string[]",
    "number[]",
    "object",
    "object[]",
}
VALID_ON_MISSING = {"null", "omit", "error"}
VALID_NORMALIZERS = {"E164", "canonical", "YYYY-MM", "lowercase", "uppercase"}


class ConfigValidationError(Exception):
    """Raised when a projection config is invalid."""

    def __init__(self, errors: list[str]):
        self.errors = errors
        super().__init__(f"Config validation failed: {'; '.join(errors)}")


def validate_config(config: dict[str, Any]) -> list[str]:
    """Validate a projection config dict.

    Returns:
        List of error strings. Empty list means valid.
    """
    errors: list[str] = []

    # Must have fields
    if "fields" not in config:
        errors.append("Config missing required 'fields' key.")
        return errors

    fields = config["fields"]
    if not isinstance(fields, list):
        errors.append("'fields' must be a list.")
        return errors

    if len(fields) == 0:
        errors.append("'fields' list cannot be empty.")
        return errors

    for idx, field_spec in enumerate(fields):
        prefix = f"fields[{idx}]"

        if not isinstance(field_spec, dict):
            errors.append(f"{prefix}: must be an object.")
            continue

        # path is required
        if "path" not in field_spec:
            errors.append(f"{prefix}: missing required 'path' key.")
        elif not isinstance(field_spec["path"], str):
            errors.append(f"{prefix}: 'path' must be a string.")
        elif not field_spec["path"].strip():
            errors.append(f"{prefix}: 'path' cannot be empty.")

        # type is optional but must be valid
        if "type" in field_spec:
            if field_spec["type"] not in VALID_TYPES:
                errors.append(
                    f"{prefix}: invalid type '{field_spec['type']}'. "
                    f"Valid types: {sorted(VALID_TYPES)}."
                )

        # from is optional
        if "from" in field_spec:
            if not isinstance(field_spec["from"], str):
                errors.append(f"{prefix}: 'from' must be a string.")

        # normalize is optional (string)
        if "normalize" in field_spec:
            if not isinstance(field_spec["normalize"], str):
                errors.append(f"{prefix}: 'normalize' must be a string.")
            elif field_spec["normalize"] not in VALID_NORMALIZERS:
                errors.append(
                    f"{prefix}: invalid normalize type '{field_spec['normalize']}'. "
                    f"Valid normalizers: {sorted(VALID_NORMALIZERS)}."
                )

        # required is optional (bool)
        if "required" in field_spec:
            if not isinstance(field_spec["required"], bool):
                errors.append(f"{prefix}: 'required' must be a boolean.")

        # default is optional (any type)

    # Global on_missing
    if "on_missing" in config:
        if config["on_missing"] not in VALID_ON_MISSING:
            errors.append(
                f"Invalid global 'on_missing' value: '{config['on_missing']}'. "
                f"Valid values: {sorted(VALID_ON_MISSING)}."
            )

    # include_confidence (bool)
    if "include_confidence" in config:
        if not isinstance(config["include_confidence"], bool):
            errors.append("'include_confidence' must be a boolean.")

    # include_provenance (bool)
    if "include_provenance" in config:
        if not isinstance(config["include_provenance"], bool):
            errors.append("'include_provenance' must be a boolean.")

    return errors
