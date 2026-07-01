"""
Location Normalizer — parse free-text location into {city, region, country}.

Handles:
- Comma-separated "City, Region, Country" patterns.
- US state abbreviation and full-name detection.
- Country name/alias → ISO-3166 alpha-2 normalization.
- Best-effort parsing; never crashes on bad input.
"""

from __future__ import annotations

import re

from models.canonical_schema import COUNTRY_ALIASES, US_STATE_ABBREVS, US_STATES
from models.field_result import FieldResult

try:
    import pycountry
except ImportError:
    pycountry = None  # type: ignore[assignment]


def _resolve_country(text: str) -> str | None:
    """Try to resolve a string to an ISO-3166 alpha-2 country code."""
    if not text:
        return None

    cleaned = text.strip()
    upper = cleaned.upper()

    # Already a 2-letter code?
    if len(upper) == 2 and upper.isalpha():
        # Check our alias table FIRST (handles UK→GB, etc.)
        if cleaned.lower() in COUNTRY_ALIASES:
            return COUNTRY_ALIASES[cleaned.lower()]
        # Verify it's a real ISO-3166 code
        if pycountry:
            try:
                result = pycountry.countries.get(alpha_2=upper)
                if result:
                    return upper
            except (KeyError, AttributeError):
                pass
        # Assume it's valid if 2 letters
        return upper

    # Check alias table
    lower = cleaned.lower()
    if lower in COUNTRY_ALIASES:
        return COUNTRY_ALIASES[lower]

    # Try pycountry fuzzy search
    if pycountry:
        try:
            results = pycountry.countries.search_fuzzy(cleaned)
            if results:
                return results[0].alpha_2
        except LookupError:
            pass

    return None


def _resolve_us_state(text: str) -> str | None:
    """Try to resolve a string to a US state abbreviation."""
    cleaned = text.strip()
    upper = cleaned.upper()

    # Check if it's already a known abbreviation
    if upper in US_STATE_ABBREVS:
        return upper

    # Check full state name
    lower = cleaned.lower()
    if lower in US_STATES:
        return US_STATES[lower]

    return None


def normalize_location(
    raw: str,
    source: str = "unknown",
) -> FieldResult:
    """Parse a free-text location string into {city, region, country}.

    Common input patterns:
    - "San Francisco, CA"
    - "San Francisco, CA, US"
    - "San Francisco, California, United States"
    - "New York"
    - "London, UK"
    - "Bangalore, India"
    - "Remote"
    """
    if not raw or not raw.strip():
        return FieldResult.fail(
            source=source,
            method="location_normalizer",
            warning="Empty location value.",
        )

    cleaned = raw.strip()
    warnings: list[str] = []

    # Handle "Remote" specially
    if cleaned.lower() in ("remote", "remote work", "work from home", "wfh"):
        return FieldResult.ok(
            value={"city": None, "region": None, "country": None},
            confidence=0.80,
            source=source,
            method="structured_field",
            warnings=["Location is 'Remote'; no geographic data extracted."],
        )

    # Split by comma
    parts = [p.strip() for p in cleaned.split(",") if p.strip()]

    city = None
    region = None
    country = None

    if len(parts) == 1:
        # Could be a country, a city, or a state
        country_code = _resolve_country(parts[0])
        if country_code:
            country = country_code
        else:
            state = _resolve_us_state(parts[0])
            if state:
                region = state
                country = "US"
            else:
                city = parts[0].title()

    elif len(parts) == 2:
        # Could be "City, Country" or "City, State"
        state = _resolve_us_state(parts[1])
        if state:
            city = parts[0].title()
            region = state
            country = "US"
        else:
            country_code = _resolve_country(parts[1])
            if country_code:
                city = parts[0].title()
                country = country_code
            else:
                city = parts[0].title()
                region = parts[1].strip().title()

    elif len(parts) >= 3:
        # "City, State/Region, Country"
        city = parts[0].title()

        # Try last part as country
        country_code = _resolve_country(parts[-1])
        if country_code:
            country = country_code
            # Middle part is region
            state = _resolve_us_state(parts[1])
            region = state if state else parts[1].strip().title()
        else:
            # Try middle as state
            state = _resolve_us_state(parts[1])
            if state:
                region = state
                country = "US"
            else:
                region = parts[1].strip().title()

    location = {
        "city": city,
        "region": region,
        "country": country,
    }

    # Determine confidence
    filled = sum(1 for v in location.values() if v is not None)
    confidence = 0.50 + (filled * 0.15)  # 0.65 - 0.95

    return FieldResult.ok(
        value=location,
        confidence=min(confidence, 1.0),
        source=source,
        method="structured_field",
        warnings=warnings,
    )
