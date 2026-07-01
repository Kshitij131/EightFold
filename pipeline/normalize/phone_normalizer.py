"""
Phone Normalizer — E.164 normalization using the `phonenumbers` library.

Handles:
- Stripping non-digit chars except leading '+'.
- Parsing with optional country hint (default US).
- Validating length.
- Outputting E.164 format.
"""

from __future__ import annotations

from models.field_result import FieldResult

try:
    import phonenumbers
except ImportError:
    phonenumbers = None  # type: ignore[assignment]


def normalize_phone(
    raw: str,
    source: str = "unknown",
    country_hint: str = "US",
) -> FieldResult:
    """Normalize a raw phone string to E.164 format."""
    if not raw or not raw.strip():
        return FieldResult.fail(
            source=source,
            method="phone_normalizer",
            warning="Empty phone value.",
        )

    cleaned = raw.strip()
    warnings: list[str] = []

    if phonenumbers is None:
        # Fallback: basic cleanup only
        digits = "".join(c for c in cleaned if c.isdigit() or c == "+")
        if len(digits) < 7:
            return FieldResult.fail(
                source=source,
                method="phone_normalizer",
                warning=f"Phone too short after cleanup: {raw.strip()}",
            )
        warnings.append("phonenumbers library not available; returned raw digits.")
        return FieldResult.ok(
            value=digits,
            confidence=0.60,
            source=source,
            method="regex_extract",
            warnings=warnings,
        )

    # Try parsing with phonenumbers
    try:
        parsed = phonenumbers.parse(cleaned, country_hint)
    except phonenumbers.NumberParseException:
        # Second attempt: strip everything except digits and leading +
        digits = "".join(c for c in cleaned if c.isdigit() or c == "+")
        if not digits:
            return FieldResult.fail(
                source=source,
                method="phone_normalizer",
                warning=f"Could not parse phone: {raw.strip()}",
            )
        try:
            parsed = phonenumbers.parse(digits, country_hint)
        except phonenumbers.NumberParseException:
            return FieldResult.fail(
                source=source,
                method="phone_normalizer",
                warning=f"Could not parse phone: {raw.strip()}",
            )

    if not phonenumbers.is_valid_number(parsed):
        # Still try to format — some numbers are "possible" but not "valid"
        if phonenumbers.is_possible_number(parsed):
            e164 = phonenumbers.format_number(
                parsed, phonenumbers.PhoneNumberFormat.E164
            )
            warnings.append(f"Phone is possible but not strictly valid: {raw.strip()}")
            return FieldResult.ok(
                value=e164,
                confidence=0.70,
                source=source,
                method="regex_extract",
                warnings=warnings,
            )
        return FieldResult.fail(
            source=source,
            method="phone_normalizer",
            warning=f"Invalid phone number: {raw.strip()}",
        )

    e164 = phonenumbers.format_number(parsed, phonenumbers.PhoneNumberFormat.E164)
    return FieldResult.ok(
        value=e164,
        confidence=1.0,
        source=source,
        method="structured_field",
        warnings=warnings,
    )


def deduplicate_phones(phones: list[str]) -> list[str]:
    """Deduplicate E.164 phone numbers preserving order."""
    seen: set[str] = set()
    result: list[str] = []
    for p in phones:
        if p not in seen:
            seen.add(p)
            result.append(p)
    return result
