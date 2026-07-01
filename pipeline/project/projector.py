"""
Projector — applies runtime config to reshape the canonical merged record.

Projection algorithm (from plan):
1. Validate config before running projection.
2. For each field, resolve `from` path or default to `path`.
3. If path fails, return MISSING sentinel, not None.
4. If default exists, use it.
5. Apply `on_missing`.
6. Apply field normalizer/transform.
7. Type check the output value.
8. Write value to output using `path` as the output key.
9. Add confidence/provenance if toggled on.
10. Validate final projected output.
"""

from __future__ import annotations

from typing import Any

from pipeline.project.config_validator import ConfigValidationError, validate_config
from pipeline.project.path_resolver import MISSING, resolve_path


class ProjectionError(Exception):
    """Raised when a required field is missing and on_missing='error'."""

    pass


def project(
    canonical: dict[str, Any],
    config: dict[str, Any],
) -> dict[str, Any]:
    """Project the canonical merged record through a config.

    Args:
        canonical: The merged canonical candidate record.
        config: The projection config dict.

    Returns:
        The projected output dict.

    Raises:
        ConfigValidationError: If the config is invalid.
        ProjectionError: If a required field is missing with on_missing='error'.
    """
    # Step 1: Validate config
    errors = validate_config(config)
    if errors:
        raise ConfigValidationError(errors)

    fields = config["fields"]
    global_on_missing = config.get("on_missing", "null")
    include_confidence = config.get("include_confidence", False)
    include_provenance = config.get("include_provenance", False)

    output: dict[str, Any] = {}
    warnings: list[str] = []

    for field_spec in fields:
        output_key = field_spec["path"]
        from_path = field_spec.get("from", output_key)
        field_type = field_spec.get("type")
        field_default = field_spec.get("default")
        field_normalize = field_spec.get("normalize")
        field_required = field_spec.get("required", False)
        field_on_missing = field_spec.get("on_missing", global_on_missing)

        # Step 2: Resolve path
        value = resolve_path(canonical, from_path)

        # Step 3: Check for MISSING
        if value is MISSING or value is None:
            # Step 4: Apply default if exists
            if field_default is not None:
                value = field_default
            else:
                # Step 5: Apply on_missing policy
                if field_on_missing == "error":
                    if field_required:
                        raise ProjectionError(
                            f"Required field '{output_key}' (from: '{from_path}') "
                            f"is missing and on_missing='error'."
                        )
                    else:
                        # Non-required fields with on_missing='error' still warn
                        warnings.append(
                            f"Field '{output_key}' (from: '{from_path}') is missing."
                        )
                        value = None

                elif field_on_missing == "omit":
                    continue  # Skip this field entirely

                else:  # "null"
                    value = None

        # Step 6: Apply field normalizer/transform
        if value is not None and field_normalize:
            value = _apply_normalize(value, field_normalize)

        # Step 7: Type check
        if value is not None and field_type:
            value = _coerce_type(value, field_type)

        # Step 8: Write to output
        _set_nested_key(output, output_key, value)

    # Step 9: Add confidence/provenance
    if include_confidence:
        confidence = canonical.get("overall_confidence", 0.0)
        output["overall_confidence"] = confidence

    if include_provenance:
        prov = canonical.get("provenance", [])
        output["provenance"] = prov

    return output


def _apply_normalize(value: Any, normalize: str) -> Any:
    """Apply a named normalization to a value."""
    if normalize == "E164":
        # Already E164 from phone normalizer, but ensure format
        if isinstance(value, str) and not value.startswith("+"):
            return f"+{value}"
        return value

    if normalize == "lowercase":
        if isinstance(value, str):
            return value.lower()
        if isinstance(value, list):
            return [v.lower() if isinstance(v, str) else v for v in value]
        return value

    if normalize == "uppercase":
        if isinstance(value, str):
            return value.upper()
        if isinstance(value, list):
            return [v.upper() if isinstance(v, str) else v for v in value]
        return value

    if normalize == "canonical":
        # Skills are already canonicalized; just pass through
        return value

    return value


def _coerce_type(value: Any, expected_type: str) -> Any:
    """Best-effort type coercion for projected values."""
    if expected_type == "string":
        if not isinstance(value, str):
            return str(value)
    elif expected_type == "number":
        if not isinstance(value, (int, float)):
            try:
                return float(value)
            except (ValueError, TypeError):
                return value
    elif expected_type == "boolean":
        if not isinstance(value, bool):
            return bool(value)
    elif expected_type == "string[]":
        if isinstance(value, list):
            return [str(v) for v in value]
        return [str(value)]
    elif expected_type == "number[]":
        if isinstance(value, list):
            result = []
            for v in value:
                try:
                    result.append(float(v))
                except (ValueError, TypeError):
                    result.append(v)
            return result
        return [value]
    elif expected_type in ("object", "object[]"):
        pass  # No coercion for objects

    return value


def _set_nested_key(output: dict, key: str, value: Any) -> None:
    """Set a value in a dict using a dotted key path.

    For example, "primary_email" sets output["primary_email"].
    "location.country" sets output["location"]["country"].
    """
    parts = key.split(".")
    current = output
    for part in parts[:-1]:
        if part not in current:
            current[part] = {}
        current = current[part]
    current[parts[-1]] = value
