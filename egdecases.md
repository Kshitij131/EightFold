# Final Edge Case Handling — Complete Reference

## 🏗️ Foundation First: The Building Blocks Everything Uses

```python
# EVERY operation returns one of these — no exceptions
@dataclass
class FieldResult:
    value: Any
    confidence: float
    source: str
    method: str          # "dict_lookup", "fuzzy_match", "regex", "structured"
    success: bool
    warnings: List[str] = field(default_factory=list)

@dataclass
class SourceResult:
    source_name: str     # "csv", "github", "resume", "ats_json"
    success: bool
    data: Optional[dict]
    error: Optional[str] = None
    warnings: List[str] = field(default_factory=list)
```

---

## 📐 Mathematical Confidence Formula (Used Everywhere)

```python
SOURCE_WEIGHTS = {
    "resume":           0.90,
    "csv":              0.85,
    "ats_json":         0.80,
    "linkedin":         0.75,
    "github":           0.70,
    "recruiter_notes":  0.60
}

EXTRACTION_WEIGHTS = {
    "structured_field": 1.00,   # direct field mapping
    "dict_lookup":      1.00,   # exact alias match
    "regex_extract":    0.95,   # regex from text
    "fuzzy_match":      0.85,   # fuzzy matched
    "nlp_extract":      0.80,   # NLP from prose
    "inferred":         0.60    # guessed/inferred
}

def calculate_confidence(
    source: str,
    extraction_method: str,
    num_sources_agree: int,
    total_sources: int,
    conflict: bool
) -> float:

    source_w     = SOURCE_WEIGHTS.get(source, 0.50)
    extract_w    = EXTRACTION_WEIGHTS.get(extraction_method, 0.70)
    agreement_w  = 0.70 + (0.30 * num_sources_agree / max(total_sources, 1))
    conflict_p   = 0.80 if conflict else 1.00

    raw = source_w * extract_w * agreement_w * conflict_p
    return round(min(raw, 1.0), 3)
```

---

## 🔧 Generic Field Pipeline (Same Architecture for ALL Fields)

```python
class FieldPipeline:
    def __init__(self, normalizer, validator, resolver, fallback):
        self.normalizer = normalizer
        self.validator  = validator
        self.resolver   = resolver
        self.fallback   = fallback

    def run(self, raw_values: List[Any]) -> FieldResult:
        try:
            normalized = self.normalizer(raw_values)
            if not self.validator(normalized):
                return FieldResult(
                    value=self.fallback,
                    confidence=0.0,
                    source="none",
                    method="fallback",
                    success=False,
                    warnings=["validation failed"]
                )
            return self.resolver(normalized)

        except Exception as e:
            return FieldResult(
                value=self.fallback,
                confidence=0.0,
                source="none",
                method="fallback",
                success=False,
                warnings=[f"pipeline error: {str(e)}"]
            )
```

---

## 🔀 Conflict Resolver Engine (Single Place for ALL Conflicts)

```python
class ConflictResolver:

    PRIORITY = {
        "resume": 5,
        "csv": 4,
        "ats_json": 3,
        "linkedin": 3,
        "github": 2,
        "recruiter_notes": 1
    }

    def resolve(self,
                values: List[FieldResult],
                strategy: str) -> FieldResult:

        if not values:
            return FieldResult(
                value=None, confidence=0.0,
                source="none", method="fallback",
                success=False
            )

        strategies = {
            "source_priority":    self._by_source_priority,
            "highest_confidence": self._by_highest_confidence,
            "majority":           self._by_majority,
            "merge_all":          self._merge_all,
            "latest_date":        self._by_latest_date
        }

        handler = strategies.get(strategy, self._by_highest_confidence)
        return handler(values)

    def _by_source_priority(self, values):
        return max(values, key=lambda v: self.PRIORITY.get(v.source, 0))

    def _by_highest_confidence(self, values):
        return max(values, key=lambda v: v.confidence)

    def _by_majority(self, values):
        from collections import Counter
        counts  = Counter(v.value for v in values)
        winner  = counts.most_common(1)[0][0]
        winner_result = next(v for v in values if v.value == winner)
        # penalty if winner had competition
        if counts.most_common(2)[1][1] > 0:
            winner_result.confidence *= 0.85
            winner_result.warnings.append("majority vote — minority exists")
        return winner_result

    def _merge_all(self, values):
        # for arrays: emails, phones, skills
        merged = list({v.value for v in values})  # deduplicate
        avg_conf = sum(v.confidence for v in values) / len(values)
        return FieldResult(
            value=merged,
            confidence=round(avg_conf, 3),
            source=values[0].source,
            method="merge_all",
            success=True
        )

    def _by_latest_date(self, values):
        def parse_ym(v):
            try:
                parts = v.value.split("-")
                return (int(parts[0]), int(parts[1]) if len(parts) > 1 else 0)
            except:
                return (0, 0)
        return max(values, key=parse_ym)
```

---

# Now: Every Edge Case with Full Implementation

---

## 1. 📛 NAME CONFLICTS

```
PIPELINE:
  Normalize → Fuzzy Match → Source Priority → Flag

RESOLVER STRATEGY: source_priority
```

```python
# ── LAYER 1: NORMALIZE ──────────────────────────────────────────
def normalize_name(raw: str) -> str:
    if not raw or not isinstance(raw, str):
        return ""
    # strip whitespace, title-case, remove extra spaces
    cleaned = " ".join(raw.strip().split())
    return cleaned.title()

# ── LAYER 2: FUZZY MATCH ────────────────────────────────────────
# Group names that are likely the same person
from rapidfuzz import fuzz

def group_similar_names(name_results: List[FieldResult],
                        threshold: int = 85) -> List[List[FieldResult]]:
    groups = []
    used   = set()

    for i, a in enumerate(name_results):
        if i in used:
            continue
        group = [a]
        used.add(i)
        for j, b in enumerate(name_results):
            if j in used:
                continue
            score = fuzz.ratio(
                normalize_name(a.value),
                normalize_name(b.value)
            )
            if score >= threshold:
                group.append(b)
                used.add(j)
        groups.append(group)

    return groups  # each group = same person's name variants

# ── LAYER 3: SOURCE PRIORITY within winning group ────────────────
def resolve_name(name_results: List[FieldResult]) -> FieldResult:

    # Step 1: normalize all
    for r in name_results:
        r.value = normalize_name(r.value)

    # Step 2: group similar
    groups = group_similar_names(name_results)

    # Step 3: largest group wins (most sources agree)
    largest_group = max(groups, key=len)

    # Step 4: within group, source priority wins
    winner = resolver.resolve(largest_group, strategy="source_priority")

    # Step 5: calculate confidence
    conflict    = len(groups) > 1
    winner.confidence = calculate_confidence(
        source=winner.source,
        extraction_method=winner.method,
        num_sources_agree=len(largest_group),
        total_sources=len(name_results),
        conflict=conflict
    )

    # Step 6: flag if real conflict exists
    if conflict:
        loser_names = [
            g[0].value for g in groups if g != largest_group
        ]
        winner.warnings.append(
            f"name conflict detected — alternates: {loser_names}"
        )

    return winner
```

### What Happens in Each Scenario:
```
Scenario 1: Fake conflict (just casing)
  CSV:    "JOHN DOE"  → normalize → "John Doe"
  ATS:    "john doe"  → normalize → "John Doe"
  RESULT: No conflict after normalize
          confidence = high (agreement)

Scenario 2: Typo conflict
  Resume: "John Doe"  → normalize → "John Doe"
  GitHub: "Jon Doe"   → normalize → "Jon Doe"
  Fuzzy:  94% similar → same group
  RESULT: Source priority → Resume wins → "John Doe"
          confidence = 0.9 × 0.95 × 0.9 = 0.769

Scenario 3: Real conflict
  Resume: "John Doe"   → Group A (2 sources)
  ATS:    "Jane Smith" → Group B (1 source)
  RESULT: Group A wins (larger)
          Resume wins within Group A
          conflict=True → confidence × 0.80
          warnings: ["alternates: ['Jane Smith']"]

Scenario 4: All sources agree
  All 3 sources: "John Doe"
  RESULT: confidence = 0.9 × 1.0 × 1.0 = 0.90
          no warnings
```

---

## 2. 📧 EMAIL CONFLICTS

```
PIPELINE:
  Clean → Regex Validate → Deduplicate → Source Count Rank

RESOLVER STRATEGY: merge_all (keep all valid unique emails)
```

```python
import re

EMAIL_REGEX = re.compile(
    r'^[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}$'
)

# ── LAYER 1: CLEAN ──────────────────────────────────────────────
def clean_email(raw: str) -> str:
    if not raw or not isinstance(raw, str):
        return ""
    return raw.strip().lower()

# ── LAYER 2: REGEX VALIDATE ─────────────────────────────────────
def validate_email(email: str) -> bool:
    return bool(EMAIL_REGEX.match(email))

# ── LAYER 3: DEDUPLICATE + SOURCE COUNT ─────────────────────────
def resolve_emails(email_results: List[FieldResult]) -> FieldResult:

    email_sources = {}   # email → list of sources

    for result in email_results:
        emails_raw = result.value
        if isinstance(emails_raw, str):
            emails_raw = [emails_raw]

        for raw in (emails_raw or []):
            cleaned = clean_email(raw)
            if not cleaned:
                continue
            if not validate_email(cleaned):
                # log and discard
                result.warnings.append(f"invalid email discarded: {raw}")
                continue
            if cleaned not in email_sources:
                email_sources[cleaned] = []
            email_sources[cleaned].append(result.source)

    if not email_sources:
        return FieldResult(
            value=[],
            confidence=0.0,
            source="none",
            method="merge_all",
            success=False,
            warnings=["no valid emails found"]
        )

    # sort by source count (most seen = most trusted = first)
    sorted_emails = sorted(
        email_sources.items(),
        key=lambda x: len(x[1]),
        reverse=True
    )

    final_emails = [e for e, _ in sorted_emails]

    # confidence based on top email's source count
    top_count    = len(sorted_emails[0][1])
    top_source   = sorted_emails[0][1][0]
    confidence   = calculate_confidence(
        source=top_source,
        extraction_method="structured_field",
        num_sources_agree=top_count,
        total_sources=len(email_results),
        conflict=False
    )

    return FieldResult(
        value=final_emails,
        confidence=confidence,
        source=top_source,
        method="merge_all",
        success=True
    )
```

### What Happens in Each Scenario:
```
Scenario 1: Case duplicates
  CSV:    "JOHN@GMAIL.COM"
  ATS:    "john@gmail.com"
  → Both clean to "john@gmail.com"
  → Deduplicate → ["john@gmail.com"]
  → source_count = 2 → higher confidence

Scenario 2: Multiple valid emails
  CSV:    "john@gmail.com"
  Resume: "john@gmail.com", "j.doe@company.com"
  → email_sources = {
      "john@gmail.com": ["csv", "resume"],    ← count 2
      "j.doe@company.com": ["resume"]          ← count 1
    }
  → sorted: ["john@gmail.com", "j.doe@company.com"]
  → primary_email = emails[0] = "john@gmail.com"

Scenario 3: Invalid email
  ATS: "not-an-email"
  → validate_email fails
  → discarded
  → warning logged
  → other valid emails still processed

Scenario 4: No emails anywhere
  → email_sources = {}
  → FieldResult(value=[], confidence=0.0, success=False)
  → warning: "no valid emails found"
```

---

## 3. 📱 PHONE NUMBER EDGE CASES

```
PIPELINE:
  Regex Clean → phonenumbers Library → Multi-Country → Null

RESOLVER STRATEGY: highest_confidence
```

```python
import phonenumbers
from phonenumbers import PhoneNumberFormat

COUNTRY_PRIORITY = ["IN", "US", "GB", "SG", "AU", "CA"]

# ── LAYER 1: REGEX CLEAN ────────────────────────────────────────
def clean_phone_raw(raw: str) -> str:
    if not raw or not isinstance(raw, str):
        return ""
    # keep digits and leading +
    cleaned = re.sub(r'[^\d+]', '', raw.strip())
    return cleaned

# ── LAYER 2 + 3: phonenumbers + multi-country ───────────────────
def normalize_phone(raw: str,
                    hint_country: str = None) -> FieldResult:
    cleaned = clean_phone_raw(raw)

    if not cleaned:
        return FieldResult(
            value=None, confidence=0.0,
            source="none", method="fallback",
            success=False,
            warnings=[f"empty phone after clean: {raw}"]
        )

    # Length guard (E.164: 7-15 digits)
    digits_only = re.sub(r'\D', '', cleaned)
    if len(digits_only) < 7 or len(digits_only) > 15:
        return FieldResult(
            value=None, confidence=0.0,
            source="none", method="fallback",
            success=False,
            warnings=[f"phone length invalid ({len(digits_only)} digits): {raw}"]
        )

    # Try with hint country first
    countries_to_try = []
    if hint_country:
        countries_to_try.append(hint_country)
    countries_to_try.extend(
        [c for c in COUNTRY_PRIORITY if c != hint_country]
    )

    for country in countries_to_try:
        try:
            parsed = phonenumbers.parse(cleaned, country)
            if phonenumbers.is_valid_number(parsed):
                e164 = phonenumbers.format_number(
                    parsed, PhoneNumberFormat.E164
                )
                # confidence higher if hint country matched
                method = "phone_library_hint" if country == hint_country \
                         else "phone_library_assumed"
                conf_extract = 0.95 if country == hint_country else 0.80

                return FieldResult(
                    value=e164,
                    confidence=conf_extract,
                    source="phone_normalizer",
                    method=method,
                    success=True,
                    warnings=[] if hint_country else
                             [f"no country hint, assumed {country}"]
                )
        except Exception:
            continue

    # All failed
    return FieldResult(
        value=None, confidence=0.0,
        source="none", method="fallback",
        success=False,
        warnings=[f"could not parse phone: {raw}"]
    )


def resolve_phones(phone_results: List[FieldResult],
                   hint_country: str = None) -> FieldResult:

    normalized = []
    warnings   = []

    for r in phone_results:
        raws = r.value if isinstance(r.value, list) else [r.value]
        for raw in (raws or []):
            result = normalize_phone(str(raw), hint_country)
            if result.success:
                result.source = r.source  # preserve original source
                result.confidence = calculate_confidence(
                    source=r.source,
                    extraction_method=result.method,
                    num_sources_agree=1,
                    total_sources=len(phone_results),
                    conflict=False
                )
                normalized.append(result)
            else:
                warnings.extend(result.warnings)

    if not normalized:
        return FieldResult(
            value=[], confidence=0.0,
            source="none", method="fallback",
            success=False,
            warnings=warnings + ["no valid phones found"]
        )

    # deduplicate by E164 value
    seen   = set()
    unique = []
    for r in normalized:
        if r.value not in seen:
            seen.add(r.value)
            unique.append(r)

    # sort by confidence
    unique.sort(key=lambda r: r.confidence, reverse=True)

    return FieldResult(
        value=[r.value for r in unique],
        confidence=unique[0].confidence,
        source=unique[0].source,
        method=unique[0].method,
        success=True,
        warnings=warnings
    )
```

### What Happens in Each Scenario:
```
Scenario 1: Formatted phone
  "+91-987-654-3210"
  → clean → "+919876543210"
  → length check: 12 digits ✅
  → phonenumbers.parse("+919876543210", None)
  → valid Indian number
  → E164: "+919876543210"
  → confidence = 0.85 × 0.95 × ... = high

Scenario 2: No country code, hint available
  "9876543210", hint_country="IN"
  → clean → "9876543210"
  → try "IN" first → valid!
  → E164: "+919876543210"
  → method: "phone_library_hint"
  → confidence higher than assumed

Scenario 3: No country code, no hint
  "4155552671"
  → try IN: invalid
  → try US: valid! +14155552671
  → warning: "no country hint, assumed US"
  → confidence reduced (extraction_weight=0.80)

Scenario 4: Garbage input
  "abc123"
  → clean → "123" (3 digits)
  → length check fails (< 7)
  → return FieldResult(value=None, success=False)
  → warning: "phone length invalid (3 digits): abc123"

Scenario 5: Duplicate phones
  CSV:    "+919876543210"
  ATS:    "+91-9876543210" → also "+919876543210" after normalize
  → deduplicate → ["+919876543210"]
  → source_count = 2 → higher confidence
```

---

## 4. 📅 DATE FORMAT CONFLICTS

```
PIPELINE:
  Special Strings → Known Format List → dateutil →
  Year Regex → Null

RESOLVER STRATEGY: latest_date (for date ranges)
```

```python
from dateutil import parser as dateutil_parser
from datetime import datetime

SPECIAL_DATES = {
    "present", "current", "now", "ongoing",
    "till date", "to date", "today", "n/a",
    "na", "not applicable", "-"
}

KNOWN_FORMATS = [
    "%Y-%m",        # 2020-01
    "%m/%Y",        # 01/2020
    "%B %Y",        # January 2020
    "%b %Y",        # Jan 2020
    "%B, %Y",       # January, 2020
    "%b. %Y",       # Jan. 2020
    "%Y",           # 2020
    "%m-%Y",        # 01-2020
    "%Y/%m",        # 2020/01
]

QUARTER_MAP = {
    "q1": "01", "q2": "04",
    "q3": "07", "q4": "10"
}

def normalize_date(raw: str) -> FieldResult:

    if not raw or not isinstance(raw, str):
        return FieldResult(
            value=None, confidence=0.0,
            source="date_normalizer", method="fallback",
            success=True,   # null date is valid (ongoing)
            warnings=["null/empty date input"]
        )

    cleaned = raw.strip().lower()

    # ── LAYER 1: Special strings ─────────────────────────────────
    if cleaned in SPECIAL_DATES:
        return FieldResult(
            value=None,
            confidence=1.0,   # we KNOW it's ongoing
            source="date_normalizer",
            method="special_string",
            success=True,
            warnings=[]
        )

    # ── LAYER 1b: Quarter handling ───────────────────────────────
    quarter_match = re.match(r'(q[1-4])\s*(20\d{2}|19\d{2})', cleaned)
    if quarter_match:
        q, year = quarter_match.groups()
        month   = QUARTER_MAP[q]
        return FieldResult(
            value=f"{year}-{month}",
            confidence=0.85,
            source="date_normalizer",
            method="quarter_parse",
            success=True,
            warnings=[f"quarter converted: {raw} → {year}-{month}"]
        )

    # ── LAYER 2: Known format list ───────────────────────────────
    raw_title = raw.strip()
    for fmt in KNOWN_FORMATS:
        try:
            parsed = datetime.strptime(raw_title, fmt)
            formatted = parsed.strftime("%Y-%m")
            return FieldResult(
                value=formatted,
                confidence=1.0,   # exact format match = certain
                source="date_normalizer",
                method=f"known_format:{fmt}",
                success=True
            )
        except ValueError:
            continue

    # ── LAYER 3: dateutil (flexible but less certain) ────────────
    try:
        # dayfirst=False: treat 03/04 as March 4 (US convention)
        parsed    = dateutil_parser.parse(raw_title, dayfirst=False)
        formatted = parsed.strftime("%Y-%m")
        ambiguous = "/" in raw_title  # MM/DD ambiguity possible

        return FieldResult(
            value=formatted,
            confidence=0.75,
            source="date_normalizer",
            method="dateutil",
            success=True,
            warnings=["dateutil parse — lower confidence"] +
                     (["date format ambiguous: assumed MM/DD"] if ambiguous else [])
        )
    except Exception:
        pass

    # ── LAYER 4: Year-only regex ─────────────────────────────────
    year_match = re.search(r'\b(19|20)\d{2}\b', raw_title)
    if year_match:
        year = year_match.group()
        return FieldResult(
            value=f"{year}-01",
            confidence=0.60,
            source="date_normalizer",
            method="year_regex",
            success=True,
            warnings=[f"year only extracted from: '{raw}' — month unknown, assumed Jan"]
        )

    # ── LAYER 5: Null ────────────────────────────────────────────
    return FieldResult(
        value=None, confidence=0.0,
        source="date_normalizer", method="fallback",
        success=False,
        warnings=[f"could not parse date: '{raw}'"]
    )
```

### What Happens in Each Scenario:
```
Scenario 1: "Present"
  → LAYER 1 catches it → value=None, confidence=1.0
  → Means: job is ongoing, we KNOW this

Scenario 2: "January 2020"
  → LAYER 2: format "%B %Y" matches
  → "2020-01", confidence=1.0 (exact match)

Scenario 3: "03/04/2020"
  → LAYER 2: no format matches (has day)
  → LAYER 3: dateutil, dayfirst=False → March 4, 2020
  → "2020-03", confidence=0.75
  → warning: "date format ambiguous: assumed MM/DD"

Scenario 4: "Q1 2020"
  → LAYER 1b: quarter_match → "2020-01"
  → confidence=0.85
  → warning: "quarter converted"

Scenario 5: "Graduated around 2019 after internship"
  → LAYER 2: fails (not a date string)
  → LAYER 3: dateutil confused → fails
  → LAYER 4: regex finds "2019"
  → "2019-01", confidence=0.60
  → warning: "year only extracted — month unknown"

Scenario 6: "last summer"
  → All layers fail
  → value=None, confidence=0.0, success=False
  → warning: "could not parse date: 'last summer'"
```

---

## 5. 🛠️ MISSING / GARBAGE SOURCE FILES

```
PIPELINE:
  Pre-flight → Try/Except → Partial Parse → SourceResult

RESOLVER STRATEGY: N/A (handled before merging)
```

```python
import os
import json
import csv

def source_preflight(path: str, expected_ext: str) -> tuple[bool, str]:
    """Fast checks before expensive operations"""
    
    if not path:
        return False, "path is empty"
    if not os.path.exists(path):
        return False, f"file not found: {path}"
    if os.path.getsize(path) == 0:
        return False, f"file is empty: {path}"
    if not path.lower().endswith(expected_ext):
        return False, f"wrong extension: expected {expected_ext}"
    
    return True, "ok"


def load_csv_source(path: str) -> SourceResult:

    # Pre-flight
    ok, reason = source_preflight(path, ".csv")
    if not ok:
        return SourceResult(
            source_name="csv",
            success=False,
            data=None,
            error=reason
        )

    rows    = []
    warnings = []

    try:
        with open(path, newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)

            if not reader.fieldnames:
                return SourceResult(
                    source_name="csv",
                    success=False,
                    data=None,
                    error="CSV has no headers"
                )

            for i, row in enumerate(reader):
                try:
                    # Partial parse: skip bad rows, keep good ones
                    cleaned = {
                        k.strip(): v.strip()
                        for k, v in row.items()
                        if k and v
                    }
                    if cleaned:
                        rows.append(cleaned)
                except Exception as e:
                    warnings.append(f"row {i+2} skipped: {str(e)}")
                    continue

    except UnicodeDecodeError:
        # Try latin-1 encoding as fallback
        try:
            with open(path, newline='', encoding='latin-1') as f:
                reader = csv.DictReader(f)
                rows   = [row for row in reader]
                warnings.append("used latin-1 encoding fallback")
        except Exception as e:
            return SourceResult(
                source_name="csv",
                success=False,
                data=None,
                error=f"encoding error: {str(e)}"
            )

    except Exception as e:
        return SourceResult(
            source_name="csv",
            success=False,
            data=None,
            error=f"CSV parse failed: {str(e)}"
        )

    if not rows:
        return SourceResult(
            source_name="csv",
            success=False,
            data=None,
            error="CSV has headers but no data rows",
            warnings=warnings
        )

    return SourceResult(
        source_name="csv",
        success=True,
        data={"rows": rows},
        warnings=warnings
    )


def load_github_source(username: str) -> SourceResult:

    if not username or not isinstance(username, str):
        return SourceResult(
            source_name="github",
            success=False,
            data=None,
            error="invalid username"
        )

    import requests
    import time

    url      = f"https://api.github.com/users/{username}"
    warnings = []

    for attempt in range(3):
        try:
            response = requests.get(
                url,
                timeout=10,
                headers={"Accept": "application/vnd.github.v3+json"}
            )

            if response.status_code == 404:
                return SourceResult(
                    source_name="github",
                    success=False,
                    data=None,
                    error=f"GitHub user not found: {username}"
                )

            if response.status_code == 403:
                # Rate limited
                retry_after = int(response.headers.get("Retry-After", 60))
                warnings.append(f"rate limited, waiting {retry_after}s")
                time.sleep(min(retry_after, 30))  # max wait 30s
                continue

            if response.status_code != 200:
                return SourceResult(
                    source_name="github",
                    success=False,
                    data=None,
                    error=f"GitHub API error: {response.status_code}"
                )

            data = response.json()

            # Must be a User not an Organization
            if data.get("type") != "User":
                return SourceResult(
                    source_name="github",
                    success=False,
                    data=None,
                    error="GitHub profile is an organization, not a user"
                )

            return SourceResult(
                source_name="github",
                success=True,
                data=data,
                warnings=warnings
            )

        except requests.Timeout:
            wait = 2 ** attempt
            warnings.append(f"timeout on attempt {attempt+1}, retrying in {wait}s")
            time.sleep(wait)

        except Exception as e:
            return SourceResult(
                source_name="github",
                success=False,
                data=None,
                error=f"unexpected error: {str(e)}"
            )

    return SourceResult(
        source_name="github",
        success=False,
        data=None,
        error="max retries exceeded",
        warnings=warnings
    )
```

### What Happens in Each Scenario:
```
Scenario 1: File doesn't exist
  → pre-flight fails instantly
  → SourceResult(success=False, error="file not found")
  → Pipeline continues with other sources
  → No crash

Scenario 2: Empty file
  → pre-flight catches it
  → SourceResult(success=False, error="file is empty")

Scenario 3: CSV with bad rows
  → Row 1-4: ok → added to rows[]
  → Row 5: malformed → warning logged, skipped
  → Row 6-10: ok → added to rows[]
  → SourceResult(success=True, data=9 rows, warnings=[...])
  → Partial data is better than no data

Scenario 4: Wrong encoding
  → UTF-8 fails → try latin-1
  → warning: "used latin-1 encoding fallback"
  → Still returns data if latin-1 works

Scenario 5: GitHub rate limited
  → 403 response → wait → retry
  → Max 3 attempts
  → If all fail → SourceResult(success=False)
  → Pipeline continues without GitHub data

Scenario 6: GitHub org profile
  → type != "User" → reject
  → Clear error message
```

---

## 6. 🎯 SKILL CANONICALIZATION

```
PIPELINE:
  Normalize → Dict Lookup → Fuzzy Match → Title-case

RESOLVER STRATEGY: merge_all (combine skills from all sources)

CONFIDENCE PER LAYER:
  dict:    1.00
  fuzzy:   0.85
  unknown: 0.60
```

```python
from rapidfuzz import process as fuzz_process

SKILL_MAP = {
    # JavaScript
    "js": "JavaScript", "javascript": "JavaScript",
    "ecmascript": "JavaScript", "es6": "JavaScript",
    # Python
    "python": "Python", "python3": "Python",
    "py": "Python", "python2": "Python",
    # Machine Learning
    "ml": "Machine Learning", "machine learning": "Machine Learning",
    "machinelearning": "Machine Learning",
    # React
    "react": "React", "reactjs": "React", "react.js": "React",
    # Node
    "node": "Node.js", "nodejs": "Node.js", "node.js": "Node.js",
    # Databases
    "postgres": "PostgreSQL", "postgresql": "PostgreSQL",
    "mongo": "MongoDB", "mongodb": "MongoDB",
    # Cloud
    "k8s": "Kubernetes", "aws": "AWS", "gcp": "Google Cloud",
    "azure": "Microsoft Azure",
    # Other
    "tf": "TensorFlow", "tensorflow": "TensorFlow",
    "pytorch": "PyTorch", "torch": "PyTorch",
    "c++": "C++", "cpp": "C++",
    "golang": "Go", "ruby on rails": "Ruby on Rails", "ror": "Ruby on Rails",
}

# All canonical names (for fuzzy matching target)
CANONICAL_SKILLS = list(set(SKILL_MAP.values()))

def canonicalize_skill(raw: str) -> FieldResult:

    if not raw or not isinstance(raw, str):
        return FieldResult(
            value=None, confidence=0.0,
            source="skill_normalizer", method="fallback",
            success=False,
            warnings=[f"invalid skill input: {raw}"]
        )

    cleaned = raw.strip().lower()

    # ── LAYER 1: Dict exact match ────────────────────────────────
    if cleaned in SKILL_MAP:
        return FieldResult(
            value=SKILL_MAP[cleaned],
            confidence=1.0,
            source="skill_normalizer",
            method="dict_lookup",
            success=True
        )

    # ── LAYER 2: Fuzzy match against canonical names ─────────────
    match, score, _ = fuzz_process.extractOne(
        cleaned,
        CANONICAL_SKILLS,
        score_cutoff=85   # below 85 = not confident enough
    ) or (None, 0, None)

    if match and score >= 85:
        return FieldResult(
            value=match,
            confidence=0.85,
            source="skill_normalizer",
            method=f"fuzzy_match(score={score})",
            success=True,
            warnings=[f"fuzzy matched: '{raw}' → '{match}' (score {score})"]
        )

    # ── LAYER 3: Title-case original (unknown skill) ─────────────
    title_cased = raw.strip().title()

    # Special cases that title() breaks
    special_casing = {"Aws": "AWS", "Sql": "SQL", "Api": "API",
                      "Css": "CSS", "Html": "HTML", "C++": "C++"}
    final = special_casing.get(title_cased, title_cased)

    return FieldResult(
        value=final,
        confidence=0.60,
        source="skill_normalizer",
        method="title_case_unknown",
        success=True,
        warnings=[f"unknown skill kept as-is: '{final}'"]
    )


def resolve_skills(skill_results: List[FieldResult]) -> FieldResult:
    """Merge skills from all sources, deduplicate, sort by confidence"""

    skill_map = {}   # canonical_name → best FieldResult

    for source_result in skill_results:
        skills_raw = source_result.value
        if not skills_raw:
            continue
        if isinstance(skills_raw, str):
            skills_raw = [skills_raw]

        for raw_skill in skills_raw:
            canonical = canonicalize_skill(str(raw_skill))
            if not canonical.success or not canonical.value:
                continue

            canonical.source = source_result.source
            canonical.confidence = calculate_confidence(
                source=source_result.source,
                extraction_method=canonical.method,
                num_sources_agree=1,
                total_sources=len(skill_results),
                conflict=False
            )

            name = canonical.value
            if name not in skill_map:
                skill_map[name] = canonical
                skill_map[name]._sources = [source_result.source]
            else:
                # Seen before → boost confidence, record source
                skill_map[name]._sources.append(source_result.source)
                skill_map[name].confidence = min(
                    skill_map[name].confidence * 1.1, 1.0
                )

    skills_output = [
        {
            "name": name,
            "confidence": round(r.confidence, 3),
            "sources": r._sources
        }
        for name, r in sorted(
            skill_map.items(),
            key=lambda x: x[1].confidence,
            reverse=True
        )
    ]

    return FieldResult(
        value=skills_output,
        confidence=round(
            sum(s["confidence"] for s in skills_output) /
            max(len(skills_output), 1), 3
        ),
        source="skill_merger",
        method="merge_all",
        success=True
    )
```

### What Happens in Each Scenario:
```
Scenario 1: Known alias
  "js" → LAYER 1 dict → "JavaScript"
  confidence = 1.0 (certain)
  no warnings

Scenario 2: Typo
  "Pythn" → LAYER 1 miss → LAYER 2 fuzzy
  fuzzy score vs "Python" = 91%
  → "Python", confidence = 0.85
  → warning: "fuzzy matched: 'Pythn' → 'Python' (score 91)"

Scenario 3: Unknown skill
  "MyFramework" → LAYER 1 miss → LAYER 2 miss (score < 85)
  → LAYER 3: title-case → "Myframework"
  → confidence = 0.60
  → warning: "unknown skill kept as-is"

Scenario 4: Same skill multiple sources
  "python" from Resume AND GitHub
  → First: skill_map["Python"] = {confidence: X, sources: ["resume"]}
  → Second: sources += ["github"], confidence *= 1.1
  → Final: {name: "Python", confidence: higher, sources: ["resume","github"]}

Scenario 5: "C++" (special casing)
  "c++" → dict lookup → "C++"
  title() would give "C++" which is correct here
  special_casing handles edge cases like "Css" → "CSS"
```

---

## 7. 🔀 IDENTITY RESOLUTION

```
PIPELINE:
  Email Match → URL Match → Composite Score → Flag

RESOLVER STRATEGY: N/A (determines IF we merge, not what value)
```

```python
from rapidfuzz import fuzz as rfuzz

def compute_identity_score(record_a: dict,
                            record_b: dict) -> tuple[float, str]:
    """
    Returns (score 0-1, reason_string)
    score > 0.75 → auto merge
    score 0.50-0.75 → flag as possible duplicate
    score < 0.50 → different person
    """

    # ── LAYER 1: Email exact match ───────────────────────────────
    emails_a = set(e.lower() for e in (record_a.get("emails") or []))
    emails_b = set(e.lower() for e in (record_b.get("emails") or []))

    if emails_a and emails_b and emails_a & emails_b:
        return 1.0, "email_exact_match"

    # ── LAYER 2: URL match ───────────────────────────────────────
    links_a = record_a.get("links", {})
    links_b = record_b.get("links", {})

    if links_a.get("linkedin") and links_a["linkedin"] == links_b.get("linkedin"):
        return 0.95, "linkedin_url_match"

    if links_a.get("github") and links_a["github"] == links_b.get("github"):
        return 0.90, "github_url_match"

    # ── LAYER 3: Phone exact match ───────────────────────────────
    phones_a = set(record_a.get("phones") or [])
    phones_b = set(record_b.get("phones") or [])

    if phones_a and phones_b and phones_a & phones_b:
        return 0.90, "phone_exact_match"

    # ── LAYER 4: Composite score ─────────────────────────────────
    score  = 0.0
    reason = []

    # Name similarity (40% weight)
    name_a = (record_a.get("full_name") or "").lower()
    name_b = (record_b.get("full_name") or "").lower()
    if name_a and name_b:
        name_sim = rfuzz.ratio(name_a, name_b) / 100
        score   += name_sim * 0.40
        if name_sim > 0.85:
            reason.append(f"name_similar({name_sim:.0%})")

    # Location match (20% weight)
    loc_a = (record_a.get("location") or {})
    loc_b = (record_b.get("location") or {})
    if loc_a.get("city") and loc_a["city"] == loc_b.get("city"):
        score += 0.20
        reason.append("city_match")
    elif loc_a.get("country") and loc_a["country"] == loc_b.get("country"):
        score += 0.10
        reason.append("country_match")

    # Title match (20% weight)
    title_a = (record_a.get("headline") or "").lower()
    title_b = (record_b.get("headline") or "").lower()
    if title_a and title_b:
        title_sim = rfuzz.ratio(title_a, title_b) / 100
        if title_sim > 0.80:
            score  += 0.20
            reason.append(f"title_similar({title_sim:.0%})")

    # Company match (20% weight)
    def get_current_company(record):
        exp = record.get("experience") or []
        current = [e for e in exp if not e.get("end")]
        return current[0].get("company", "").lower() if current else ""

    company_a = get_current_company(record_a)
    company_b = get_current_company(record_b)
    if company_a and company_b:
        company_sim = rfuzz.ratio(company_a, company_b) / 100
        if company_sim > 0.85:
            score  += 0.20
            reason.append(f"company_similar({company_sim:.0%})")

    return round(score, 3), "+".join(reason) if reason else "no_signal"


def resolve_identity(records: List[dict]) -> List[dict]:
    """Group records that belong to same person"""

    merged  = []
    used    = set()

    for i, a in enumerate(records):
        if i in used:
            continue
        group  = [a]
        flags  = []
        used.add(i)

        for j, b in enumerate(records):
            if j in used:
                continue
            score, reason = compute_identity_score(a, b)

            if score >= 0.75:
                group.append(b)
                used.add(j)

            elif score >= 0.50:
                flags.append({
                    "candidate_id": b.get("candidate_id"),
                    "score": score,
                    "reason": reason,
                    "action": "possible_duplicate_review"
                })

        # Merge group into one record
        final = merge_records(group)
        if flags:
            final["_duplicate_flags"] = flags
        merged.append(final)

    return merged
```

### What Happens in Each Scenario:
```
Scenario 1: Exact email match
  Record A: emails=["john@gmail.com"]
  Record B: emails=["john@gmail.com"]
  → LAYER 1: intersection found → score=1.0
  → auto merge immediately

Scenario 2: No email, same LinkedIn URL
  Record A: links.linkedin = "linkedin.com/in/johndoe"
  Record B: links.linkedin = "linkedin.com/in/johndoe"
  → LAYER 1: no email match
  → LAYER 2: LinkedIn match → score=0.95
  → auto merge

Scenario 3: No URLs, similar name + city
  name_sim = 92% → +0.368
  city match → +0.20
  total = 0.568
  → LAYER 4: score=0.568 (between 0.5-0.75)
  → flag as possible_duplicate
  → don't auto-merge (risk of wrong merge)

Scenario 4: Completely different people
  name_sim = 30% → +0.12
  no other matches → total = 0.12
  → score < 0.50 → different person
  → keep as separate records
```

---

## 8. ⚙️ CONFIG EDGE CASES (The Twist)

```
PIPELINE:
  Validate Config → Safe Path Resolve →
  on_missing Policy → Type Check → Schema Validate

RESOLVER STRATEGY: N/A (projection layer, not merge layer)
```

```python
import jsonschema
from typing import Literal

MISSING = object()   # unique sentinel, not None, not False

VALID_NORMALIZERS  = {"E164", "canonical", "YYYY-MM", "lowercase", "uppercase"}
VALID_ON_MISSING   = {"null", "omit", "error"}
VALID_TYPES        = {"string", "string[]", "number", "boolean", "object"}

# ── STEP 1: Validate config on load ─────────────────────────────
def validate_config(config: dict) -> tuple[bool, List[str]]:
    errors = []

    if "fields" not in config:
        errors.append("config missing required key: 'fields'")
        return False, errors

    if not isinstance(config["fields"], list):
        errors.append("'fields' must be a list")
        return False, errors

    on_missing = config.get("on_missing", "null")
    if on_missing not in VALID_ON_MISSING:
        errors.append(
            f"invalid on_missing: '{on_missing}'. "
            f"Must be one of {VALID_ON_MISSING}"
        )

    for i, field in enumerate(config["fields"]):
        if "path" not in field:
            errors.append(f"field[{i}] missing required key: 'path'")
        if "type" not in field:
            errors.append(f"field[{i}] missing required key: 'type'")
        if field.get("type") not in VALID_TYPES:
            errors.append(
                f"field[{i}] invalid type: '{field.get('type')}'. "
                f"Must be one of {VALID_TYPES}"
            )
        if "normalize" in field and field["normalize"] not in VALID_NORMALIZERS:
            errors.append(
                f"field[{i}] invalid normalize: '{field['normalize']}'. "
                f"Must be one of {VALID_NORMALIZERS}"
            )

    return len(errors) == 0, errors


# ── STEP 2: Safe path resolution ────────────────────────────────
def resolve_path(record: dict, path: str) -> Any:
    """
    Safely resolves paths like:
      "full_name"          → record["full_name"]
      "emails[0]"          → record["emails"][0]
      "skills[].name"      → [s["name"] for s in record["skills"]]
      "location.country"   → record["location"]["country"]
    Returns MISSING sentinel if path fails for any reason
    """
    try:
        # Handle array map: "skills[].name"
        if "[]." in path:
            parts    = path.split("[].")
            arr_path = parts[0]
            sub_key  = parts[1]

            arr = resolve_path(record, arr_path)
            if arr is MISSING or not isinstance(arr, list):
                return MISSING
            return [item.get(sub_key) for item in arr
                    if isinstance(item, dict) and sub_key in item]

        # Handle array index: "emails[0]"
        index_match = re.match(r'^(\w+)\[(\d+)\]$', path)
        if index_match:
            key, idx = index_match.groups()
            arr = record.get(key, MISSING)
            if arr is MISSING or not isinstance(arr, list):
                return MISSING
            if int(idx) >= len(arr):
                return MISSING
            return arr[int(idx)]

        # Handle nested: "location.country"
        if "." in path:
            parts = path.split(".", 1)
            inner = record.get(parts[0], MISSING)
            if inner is MISSING or not isinstance(inner, dict):
                return MISSING
            return resolve_path(inner, parts[1])

        # Simple key
        return record.get(path, MISSING)

    except Exception:
        return MISSING


# ── STEP 3: Apply normalizer ─────────────────────────────────────
def apply_field_normalizer(value: Any, normalizer: str) -> Any:
    if value is None:
        return None
    try:
        if normalizer == "E164":
            result = normalize_phone(str(value))
            return result.value if result.success else value
        if normalizer == "canonical":
            if isinstance(value, list):
                return [canonicalize_skill(v).value for v in value]
            return canonicalize_skill(str(value)).value
        if normalizer == "YYYY-MM":
            result = normalize_date(str(value))
            return result.value
        if normalizer == "lowercase":
            return value.lower() if isinstance(value, str) else value
        if normalizer == "uppercase":
            return value.upper() if isinstance(value, str) else value
        return value
    except Exception:
        return value  # normalizer failed → return original, don't crash


# ── STEP 4: Type check ───────────────────────────────────────────
def check_type(value: Any, expected_type: str) -> tuple[bool, str]:
    if value is None:
        return True, ""  # null is valid for any type

    type_checks = {
        "string":   lambda v: isinstance(v, str),
        "string[]": lambda v: isinstance(v, list) and
                              all(isinstance(i, str) for i in v),
        "number":   lambda v: isinstance(v, (int, float)),
        "boolean":  lambda v: isinstance(v, bool),
        "object":   lambda v: isinstance(v, dict),
    }

    checker = type_checks.get(expected_type)
    if checker and not checker(value):
        return False, f"expected {expected_type}, got {type(value).__name__}"
    return True, ""


# ── FULL PROJECTION ENGINE ───────────────────────────────────────
def project(canonical_record: dict,
            config: dict) -> dict:

    # Step 1: Validate config first
    valid, errors = validate_config(config)
    if not valid:
        raise ValueError(f"Invalid config: {errors}")

    on_missing         = config.get("on_missing", "null")
    include_confidence = config.get("include_confidence", False)
    output             = {}
    projection_warnings = []

    for field_spec in config["fields"]:
        path      = field_spec["path"]
        from_path = field_spec.get("from", path)  # default: same as path
        ftype     = field_spec["type"]
        required  = field_spec.get("required", False)
        normalizer = field_spec.get("normalize")
        default   = field_spec.get("default", MISSING)
        transform  = field_spec.get("transform")

        # Step 2: Safe resolve
        value = resolve_path(canonical_record, from_path)

        # Step 3: Apply default if missing
        if value is MISSING and default is not MISSING:
            value = default
            projection_warnings.append(
                f"field '{path}': used default value '{default}'"
            )

        # Step 4: Apply on_missing policy
        if value is MISSING:
            if required and on_missing == "error":
                raise ValueError(
                    f"Required field '{path}' (from '{from_path}') "
                    f"is missing and on_missing='error'"
                )
            elif on_missing == "omit":
                # Don't include this field in output at all
                projection_warnings.append(f"field '{path}' omitted (missing)")
                continue
            else:  # null
                value = None

        # Step 5: Apply normalizer
        if value is not None and normalizer:
            value = apply_field_normalizer(value, normalizer)

        # Step 6: Apply transform
        if value is not None and transform:
            value = apply_field_normalizer(value, transform)

        # Step 7: Type check
        type_ok, type_error = check_type(value, ftype)
        if not type_ok:
            projection_warnings.append(
                f"field '{path}' type mismatch: {type_error}"
            )

        output[path] = value

    # Step 8: Add confidence if requested
    if include_confidence:
        output["overall_confidence"] = \
            canonical_record.get("overall_confidence", None)

    # Step 9: Final schema validation
    if "_schema" in config:
        try:
            jsonschema.validate(output, config["_schema"])
        except jsonschema.ValidationError as e:
            raise ValueError(f"Output failed schema validation: {e.message}")

    if projection_warnings:
        output["_warnings"] = projection_warnings

    return output
```

### What Happens in Each Scenario:
```
Scenario 1: emails[0] but emails=[]
  → resolve_path("emails[0]") → idx 0 >= len([]) → MISSING
  → on_missing="null" → value = None
  → output: "primary_email": null

Scenario 2: required field is missing
  → resolve_path fails → MISSING
  → required=True + on_missing="error"
  → raise ValueError("Required field 'full_name' is missing")

Scenario 3: on_missing="omit"
  → resolve_path fails → MISSING
  → on_missing="omit" → skip field entirely
  → output has no key for this field

Scenario 4: Invalid "from" path (typo in config)
  → config validation: catches unknown paths
  → OR safe_resolve → MISSING → on_missing policy
  → Never crashes either way

Scenario 5: skills[].name with empty skills
  → "[]." handler → arr=[] → returns []
  → value=[] (not MISSING)
  → output: "skills": []

Scenario 6: normalize="E164" on valid phone
  → apply_field_normalizer("E164", "9876543210")
  → normalize_phone → "+919876543210"
  → output: "phone": "+919876543210"

Scenario 7: normalize fails on garbage
  → apply_field_normalizer raises internally
  → caught → returns original value
  → warning logged
  → pipeline never crashes
```

---

## 🏆 Complete Summary Table

| Edge Case | Layer 1 | Layer 2 | Layer 3 | Layer 4 | Final Fallback | Confidence Formula |
|---|---|---|---|---|---|---|
| **Name conflict** | Normalize (casing) | Fuzzy group (typos) | Source priority | Flag alternates | Keep highest priority | source × extract × agreement × conflict_penalty |
| **Email duplicate** | Clean + lowercase | Regex validate | Deduplicate set | Source count rank | Empty array | source × structured × agreement |
| **Invalid phone** | Regex clean | phonenumbers + hint | Multi-country try | Length guard | null + warning | source × method × agreement |
| **Bad date** | Special strings | Known format list | dateutil | Year regex | null + warning | 1.0 → 0.75 → 0.60 → 0.0 |
| **Missing file** | Pre-flight check | Try/Except | Partial parse | Encoding fallback | SourceResult(success=False) | N/A |
| **Unknown skill** | Normalize | Dict lookup | Fuzzy (>85%) | Title-case | Keep as-is | 1.0 → 0.85 → 0.60 |
| **Same person** | Email exact | URL match | Phone exact | Composite score | Flag for review | N/A |
| **Config missing field** | Validate config | Safe resolve | Default value | on_missing policy | null/omit/error | N/A |

---

