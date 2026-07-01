# EightFold Candidate Profile Pipeline – Technical Design (One Pager)

## 1. Pipeline Architecture

```text
                Raw Candidate Sources
      (CSV | Resume | GitHub | Recruiter Notes)
                        │
                        ▼
                    Ingest Layer
            (Load files / APIs safely)
                        │
                        ▼
                    Extraction
      (Structured Parsing + LLM for Notes)
                        │
                        ▼
                 Normalization
 (Emails • Phones • Dates • Skills • Locations)
                        │
                        ▼
        Merge & Conflict Resolution Engine
                        │
                        ▼
             Confidence Assignment
                        │
                        ▼
        Runtime Projection (Config Driven)
                        │
                        ▼
                Output Validation
                        │
                        ▼
             Canonical Candidate JSON
```

---

## 2. Canonical Candidate Schema

| Field | Type | Normalization |
|--------|------|---------------|
| candidate_id | String | Generated ID |
| full_name | String | Trimmed & Title Case |
| emails | String[] | Lowercase |
| phones | String[] | E.164 |
| location | Object | City / Region / ISO-3166 Country |
| links | Object | GitHub / LinkedIn / Portfolio |
| headline | String | Normalized |
| years_experience | Number | Parsed |
| skills | Object[] | Canonical names |
| experience | Object[] | Dates → YYYY-MM |
| education | Object[] | Structured |
| provenance | Object[] | Source + Method |
| overall_confidence | Float | 0–1 |

---

## 3. Merge & Conflict Resolution

Different fields use different merge strategies.

| Field | Strategy |
|--------|----------|
| Full Name | Fuzzy grouping (85%) → Source Priority |
| Emails | Merge all unique values |
| Phones | Merge all unique values |
| Skills | Merge, deduplicate & combine sources |
| Experience | Resume preferred + append non-duplicates |
| Education | Resume preferred + append non-duplicates |
| Headline / Location | Field-specific source priority |

### Preferred Source by Field

| Source | Best Used For |
|--------|----------------|
| CSV | Identity & Contact Information |
| Resume | Experience, Education & Skills |
| GitHub | Developer Links & Technical Skills |
| Recruiter Notes | Supplementary Information |

---

## 4. Confidence Assignment

Each merged field receives a confidence score using:

```
Confidence =
Source Weight
× Extraction Weight
× Agreement Weight
× Conflict Penalty
```

Signals considered:

- Source reliability
- Extraction method
- Multi-source agreement
- Conflicting values

Overall profile confidence is computed as a weighted aggregation across important fields.

---

## 5. Runtime Projection Layer (Assignment Twist)

The pipeline separates the **canonical profile** from the **final output**.

A runtime JSON configuration controls:

- Field selection
- Field renaming
- Path mapping
- Optional normalization
- Confidence / provenance inclusion
- Missing-value handling (`null`, `omit`, `error`)

The projected output is validated before being returned.

---

## 6. Edge Cases Handled

| Edge Case | Handling |
|-----------|----------|
| Missing / invalid input file | Source marked failed; pipeline continues |
| Resume extraction failure | Warning + partial extraction |
| Recruiter Notes LLM failure | Retry once → fail only notes source |
| Invalid LLM JSON | Pydantic validation rejects invalid output |
| Duplicate emails / phones | Normalize then deduplicate |
| Name variations | Fuzzy grouping + source priority |
| Invalid projection path | Safe resolver + configurable `on_missing` |
| Missing projected field | `null`, `omit` or `error` |
| Duplicate skills across sources | Merge & increase confidence |
| Source conflicts | Field-specific merge strategy + confidence penalty |

---

## 7. Deliberately Left Out

- OCR for scanned/image PDFs
- Persistent database layer
- Distributed / asynchronous processing
- LinkedIn scraping
- Manual duplicate-review workflow

---

### Design Principles

- Deterministic & Explainable Pipeline
- Modular Layered Architecture
- Schema-Driven Validation
- Configurable Output Projection
- Graceful Failure Recovery
- Provenance & Confidence for Every Field