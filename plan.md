# Final Refined Project Plan

## 1. Project Goal

Build a deterministic candidate-profile transformer that turns messy multi-source candidate data into one clean canonical profile.

The pipeline must:

- Read candidate inputs from at least one structured source and one unstructured source.
- Extract useful fields such as name, email, phone, location, links, headline, skills, experience, and education.
- Normalize values into consistent formats.
- Merge conflicting source values into one canonical record.
- Track provenance and confidence for every important field.
- Support a runtime output config that reshapes the final JSON without changing the core engine.
- Validate both the canonical record and the projected output.

Core idea:

```text
Messy sources -> canonical candidate record -> config-shaped projected output
```

The canonical record is the source of truth. The projection layer is only responsible for changing the final output shape.

Pdfminer can be installed using pip install pdfminer.six
```
from pdfminer.high_level import extract_text

text = extract_text("example.pdf")
print(text)
```

## 2. Confirmed Source Scope

Minimum requirement:

- Structured source: Recruiter CSV
- Unstructured source: at least one of Resume PDF, GitHub profile, or Recruiter Notes

Planned project sources:

| Source | Type | Method | Trust Weight |
|---|---:|---|---:|
| Recruiter CSV | Structured | `csv.DictReader` | 0.85 |
| Resume PDF | Unstructured | `pdfminer.six` -> deterministic regex/rules | 0.90 |
| GitHub Profile | Unstructured/API | GitHub REST API + repo language aggregation | 0.70 |
| Recruiter Notes | Unstructured | text read -> Gemini Flash with `temperature=0`, JSON validation, retry once | 0.60 |

Recommended implementation order:

1. Build the full core pipeline with CSV plus one unstructured source first.
2. Add GitHub next because it is structured JSON from an API and easy to validate.
3. Add Resume PDF with deterministic PDF text parsing plus rules.
4. Add Recruiter Notes through the shared LLM extractor.

Important LLM boundary:

```text
LLM is used only for recruiter notes.
Resume PDF parsing stays deterministic: pdfminer.six text extraction plus regex/rule-based parsing.
```

This gives a working submission early, then improves completeness.

## 3. High-Level Architecture

```text
Ingest -> Extract -> Normalize -> Merge -> Project -> Validate -> Output
```

Layer responsibilities:

| Layer | Responsibility |
|---|---|
| Ingest | Load raw files/API responses safely. Never crash on missing or malformed sources. |
| Extract | Convert source-specific raw data into the shared canonical source shape. |
| Normalize | Convert field values into standard formats. |
| Merge | Combine source records into one canonical profile with provenance and confidence. |
| Project | Apply runtime config: select, rename, remap, normalize, omit/null/error on missing. |
| Validate | Check canonical output and projected output against expected schema/types. |
| Output | Emit JSON through CLI to stdout or a file. |

Important design rule:

```text
Source extractors may produce partial data, but they must always output the same canonical source shape.
Only the projection layer is allowed to reshape the final user-facing output.
```

## 4. Final Output Shape

The final JSON should keep every intermediate source record before the merge, then show the merged canonical profile and projected output.

```json
{
  "csv": {},
  "resume": {},
  "github": {},
  "notes": {},
  "merged": {},
  "projected": {},
  "pipeline_meta": {}
}
```

Meaning:

| Key | Purpose |
|---|---|
| `csv` | Normalized CSV source record, or a failed-source object if unavailable. |
| `resume` | Normalized resume source record, or a failed-source object if unavailable. |
| `github` | Normalized GitHub source record, or a failed-source object if unavailable. |
| `notes` | Normalized recruiter-notes source record, or a failed-source object if unavailable. |
| `merged` | The canonical candidate profile. This is the main source of truth. |
| `projected` | The requested output shape after applying config. |
| `pipeline_meta` | Run metadata, succeeded/failed sources, warnings, config used. |

If no custom config is supplied, `projected` should follow the default output schema.

Rule:

```text
Never throw away source-level JSON after merging.
The reviewer should be able to compare csv/resume/github/notes against merged.
```

## 5. Canonical Candidate Schema

The canonical record should contain:

| Field | Type | Normalization |
|---|---|---|
| `candidate_id` | string | Stable generated ID from strong identity signal. |
| `full_name` | string or null | Trimmed, title-cased, whitespace normalized. |
| `emails` | string[] | Lowercase, regex-validated, deduplicated. |
| `phones` | string[] | E.164 format where possible. |
| `location` | object | `{city, region, country}`, country as ISO-3166 alpha-2. |
| `links` | object | `{linkedin, github, portfolio, other}`. |
| `headline` | string or null | Best trusted title/headline. |
| `years_experience` | number or null | Parsed or extracted if available. |
| `skills` | object[] | `[{name, confidence, sources}]`, canonical skill names. |
| `experience` | object[] | `[{company, title, start, end, summary}]`, dates as `YYYY-MM`. |
| `education` | object[] | `[{institution, degree, field, end_year}]`. |
| `provenance` | object[] | `[{field, source, method, confidence}]`. |
| `overall_confidence` | number | Weighted confidence across important fields. |

## 6. Core Data Models

Every field operation should return a `FieldResult`.

```python
@dataclass
class FieldResult:
    value: Any
    confidence: float
    source: str
    method: str
    success: bool
    warnings: list[str] = field(default_factory=list)
```

Every source loader should return a `SourceResult`.

```python
@dataclass
class SourceResult:
    source_name: str
    success: bool
    data: Optional[dict]
    error: Optional[str] = None
    warnings: list[str] = field(default_factory=list)
```

Rule:

```text
Loaders and extractors should return warnings/errors as data.
They should not crash the pipeline unless the CLI arguments or config are invalid.
```

## 7. Proposed Folder Structure

```text
candidate-pipeline/
  main.py
  requirements.txt
  README.md
  plan.md

  configs/
    default_schema.json
    custom_schema.json

  data/
    sample_candidate.csv
    sample_resume.pdf
    sample_notes.txt

  results/
    .gitkeep

  models/
    field_result.py
    source_result.py
    canonical_schema.py

  pipeline/
    ingest/
      base_loader.py
      csv_loader.py
      pdf_loader.py
      github_loader.py
      notes_loader.py

    extract/
      csv_extractor.py
      github_extractor.py
      pdf_extractor.py
      notes_extractor.py
      llm_extractor.py

    normalize/
      name_normalizer.py
      email_normalizer.py
      phone_normalizer.py
      date_normalizer.py
      skill_normalizer.py
      location_normalizer.py

    merge/
      identity_resolver.py
      conflict_resolver.py
      confidence_engine.py
      merger.py

    project/
      config_validator.py
      path_resolver.py
      projector.py

    validate/
      output_validator.py

  tests/
    test_normalizers.py
    test_merge.py
    test_projection.py
    test_pipeline_e2e.py
    gold_profile.json
```

## 8. Source-Specific Plan

### 8.1 Recruiter CSV

Input:

```text
name,email,phone,current_company,title,location
```

Mapping:

| CSV Column | Canonical Field | Notes |
|---|---|---|
| `name` | `full_name` | Normalize casing and spacing. |
| `email` | `emails[]` | Lowercase and validate. |
| `phone` | `phones[]` | Normalize to E.164. |
| `title` | `headline` | Keep as headline/title. |
| `current_company` | `experience[0].company` | Create partial current experience. |
| `location` | `location` | Parse into city, region, country when possible. |

CSV should not invent missing fields. Missing skills, education, and links should become empty lists/nulls.

### 8.2 GitHub Profile

API calls:

```text
GET https://api.github.com/users/{username}
GET https://api.github.com/users/{username}/repos?sort=stars&per_page=10
```

Mapping:

| GitHub Field | Canonical Field | Notes |
|---|---|---|
| `name` | `full_name` | Lower trust than resume/CSV. |
| `bio` | `headline` | Raw headline text. |
| `email` | `emails[]` | Often null/private. |
| `location` | `location` | Free text, normalize best effort. |
| `blog` | `links.portfolio` | If present. |
| `html_url` | `links.github` | Strong identity signal. |
| repo `language` | `skills[]` | Inferred skill, lower confidence. |

GitHub edge rules:

- Reject profiles where `type != "User"`.
- On 404, return failed `SourceResult`.
- On timeout or rate-limit, retry up to 3 times.
- If all retries fail, continue without GitHub.

### 8.3 Resume PDF

Process:

```text
PDF file -> pdfminer.six raw text -> deterministic regex/rules -> canonical source JSON
```

Rules:

- Use the same target canonical shape as every source.
- Do not use an LLM for resume parsing.
- Extract emails with regex.
- Extract phones with regex, then normalize with the phone normalizer.
- Extract links with URL regex and domain checks.
- Extract skills by scanning text against the canonical skill dictionary and aliases.
- Extract dates with the shared date normalizer.
- Extract experience and education with conservative section-based rules.
- If a field cannot be confidently parsed, return null or an empty array with a warning.
- Never silently invent exact dates, education, or companies.
- If PDF text extraction fails, mark only the resume source as failed and continue.

### 8.4 Recruiter Notes

Process:

```text
TXT file -> raw text -> Gemini Flash temperature=0 -> validated JSON
```

Rules:

- This is the only planned LLM usage in the project.
- Treat notes as lower trust than candidate-owned sources.
- Use notes mainly for skills, rough years of experience, role hints, and extra contact info.
- Missing fields should be explicit null/empty arrays.
- Invalid LLM output should fail only the notes source, not the whole run.

## 9. Normalization Rules

| Field | Method |
|---|---|
| Names | Strip, collapse whitespace, title-case, fuzzy group only during merge. |
| Emails | Strip, lowercase, regex validate, discard invalid with warning. |
| Phones | Strip non-digits except leading `+`, validate length, parse with `phonenumbers`, output E.164. |
| Dates | Special strings -> null, known formats -> `YYYY-MM`, quarter strings -> first month, fallback year regex. |
| Skills | Dict lookup -> fuzzy match -> title-case fallback. |
| Location | Parse comma-separated text, normalize country to ISO-3166 alpha-2. |
| Links | Normalize empty strings to null, keep valid URLs as-is unless simple cleanup is obvious. |

## 10. Merge and Conflict Resolution

### 10.1 Identity Resolution

For this submission, if one CSV, one resume, one GitHub username, and one notes file are passed together, assume they belong to the same candidate.

For batch mode or future extension:

| Signal | Score | Action |
|---|---:|---|
| Exact normalized email match | 1.00 | Auto merge |
| Exact LinkedIn URL match | 0.95 | Auto merge |
| Exact GitHub URL match | 0.90 | Auto merge |
| Exact E.164 phone match | 0.90 | Auto merge |
| Composite score >= 0.75 | 0.75+ | Auto merge |
| Composite score 0.50-0.75 | 0.50+ | Flag possible duplicate |
| Composite score < 0.50 | < 0.50 | Keep separate |

Composite score:

```text
name_similarity * 0.40
+ city_or_country_match * 0.20
+ title_similarity * 0.20
+ company_similarity * 0.20
```

### 10.2 Field-Level Merge Strategy

| Field | Strategy | Preferred Source Order |
|---|---|---|
| `full_name` | Source priority after fuzzy grouping | resume > csv > notes > github |
| `emails` | Merge all valid unique values | csv > resume > notes > github |
| `phones` | Merge all valid unique values | csv > resume > notes > github |
| `headline` | Source priority | resume > github > csv > notes |
| `years_experience` | Source priority | resume > notes > csv > github |
| `location` | Source priority | csv > resume > github > notes |
| `links.github` | Source priority | github > resume > csv > notes |
| `links.portfolio` | Source priority | github > resume > csv > notes |
| `skills` | Merge all canonical skills | all sources |
| `experience` | Source priority, then merge non-duplicates | resume > notes > csv > github |
| `education` | Source priority | resume > notes > csv > github |

Why skills are merge-all:

```text
Skills are additive. If GitHub says Python and resume says AWS, both can be true.
After canonicalization, duplicates are merged and confidence increases when more sources agree.
```

## 11. Confidence Design

Use a simple mathematical formula that is explainable in the README and interview.

```python
confidence = (
    source_weight
    * extraction_weight
    * agreement_weight
    * conflict_penalty
)
```

Source weights:

```python
SOURCE_WEIGHTS = {
    "resume": 0.90,
    "csv": 0.85,
    "ats_json": 0.80,
    "linkedin": 0.75,
    "github": 0.70,
    "recruiter_notes": 0.60
}
```

Extraction weights:

```python
EXTRACTION_WEIGHTS = {
    "structured_field": 1.00,
    "dict_lookup": 1.00,
    "regex_extract": 0.95,
    "fuzzy_match": 0.85,
    "llm_extract": 0.80,
    "inferred": 0.60
}
```

Agreement weight:

```python
agreement_weight = 0.70 + (0.30 * num_sources_agree / max(total_sources, 1))
```

Conflict penalty:

```python
conflict_penalty = 0.80 if conflict else 1.00
```

Overall confidence:

```text
weighted average of:
full_name, emails, phones, skills, experience, education
```

Suggested weights:

| Field | Weight |
|---|---:|
| `full_name` | 0.20 |
| `emails` | 0.20 |
| `phones` | 0.10 |
| `skills` | 0.20 |
| `experience` | 0.20 |
| `education` | 0.10 |

## 12. Projection Layer: The Required Twist

The runtime config reshapes the canonical record without changing extraction or merge logic.

Example:

```json
{
  "fields": [
    {"path": "full_name", "type": "string", "required": true},
    {"path": "primary_email", "from": "emails[0]", "type": "string", "required": true},
    {"path": "phone", "from": "phones[0]", "type": "string", "normalize": "E164"},
    {"path": "skills", "from": "skills[].name", "type": "string[]", "normalize": "canonical"}
  ],
  "include_confidence": true,
  "include_provenance": false,
  "on_missing": "null"
}
```

Supported config features:

| Feature | Example | Behavior |
|---|---|---|
| Select fields | `fields` list | Output only requested fields. |
| Rename/remap | `path: primary_email`, `from: emails[0]` | Read one canonical path and write another output key. |
| Normalize per field | `normalize: E164` | Apply output-specific normalization. |
| Include confidence | `include_confidence: true` | Add `overall_confidence`. |
| Include provenance | `include_provenance: true` | Add provenance details if requested. |
| Missing policy | `on_missing: null/omit/error` | Decide what to do when a value is missing. |
| Defaults | `default: "US"` | Use default before missing policy. |

Path resolver must support:

| Path Type | Example |
|---|---|
| Simple key | `full_name` |
| Nested key | `location.country` |
| Array index | `emails[0]` |
| Array map | `skills[].name` |
| Nested array index | `experience[0].summary` |

Projection algorithm:

1. Validate config before running projection.
2. For each field, resolve `from` path or default to `path`.
3. If path fails, return a `MISSING` sentinel, not `None`.
4. If default exists, use it.
5. Apply `on_missing`.
6. Apply field normalizer/transform.
7. Type check the output value.
8. Write value to output using `path` as the output key.
9. Add confidence/provenance if toggled on.
10. Validate final projected output.

Missing policies:

| Policy | Behavior |
|---|---|
| `null` | Include key with `null`. |
| `omit` | Do not include the key. |
| `error` | Raise a clear config/projection error for required missing fields. |

## 13. Edge Case Handling Methods

These methods come from `egdecases.md` and should be implemented in the matching module.

| Edge Case | Handling Method | Module |
|---|---|---|
| Missing file | Pre-flight check path, extension, size; return failed `SourceResult`. | `ingest/base_loader.py` |
| Empty file | Pre-flight catches zero-byte file; pipeline continues. | `ingest/base_loader.py` |
| Wrong file extension | Fail source with clear error. | `ingest/base_loader.py` |
| Bad CSV rows | Parse row-by-row; skip malformed rows; keep good rows; add warnings. | `ingest/csv_loader.py` |
| CSV encoding issue | Try UTF-8 first, then Latin-1 fallback with warning. | `ingest/csv_loader.py` |
| GitHub timeout | Retry with exponential backoff up to 3 attempts. | `ingest/github_loader.py` |
| GitHub rate limit | Respect `Retry-After` up to a capped wait; then retry. | `ingest/github_loader.py` |
| GitHub 404 | Return failed source: user not found. | `ingest/github_loader.py` |
| GitHub organization profile | Reject `type != User`. | `ingest/github_loader.py` |
| Resume PDF parsing drift | Use deterministic `pdfminer.six` text extraction plus regex/rules; no LLM. | `extract/pdf_extractor.py` |
| Resume field not confidently parsed | Return null/empty array with warning instead of guessing. | `extract/pdf_extractor.py` |
| Notes LLM nondeterminism | Use `temperature=0`; keep prompts fixed; validate JSON. | `extract/llm_extractor.py` |
| Notes LLM invalid JSON | Retry once; if still invalid, fail only the notes source. | `extract/llm_extractor.py` |
| Name casing conflict | Normalize whitespace and title-case before comparison. | `normalize/name_normalizer.py` |
| Name typo conflict | Fuzzy group names with threshold 85; largest group wins. | `merge/conflict_resolver.py` |
| Real name conflict | Source priority wins; add warning with alternates; reduce confidence. | `merge/conflict_resolver.py` |
| Email case duplicate | Lowercase and deduplicate. | `normalize/email_normalizer.py` |
| Invalid email | Regex validate and discard invalid email with warning. | `normalize/email_normalizer.py` |
| Multiple emails | Keep all valid unique emails; sort strongest/most repeated first. | `merge/conflict_resolver.py` |
| Phone without country code | Try hint country first, then priority list. | `normalize/phone_normalizer.py` |
| Invalid phone length | Return null/failed field result with warning. | `normalize/phone_normalizer.py` |
| Duplicate phones | Normalize to E.164 first, then deduplicate. | `normalize/phone_normalizer.py` |
| `Present` or `Current` date | Normalize to `null` end date with high confidence. | `normalize/date_normalizer.py` |
| Quarter date | Convert `Q1 2020` to `2020-01`, `Q2` to `2020-04`, etc. | `normalize/date_normalizer.py` |
| Ambiguous date | Use known formats first, then `dateutil`; warn on ambiguity. | `normalize/date_normalizer.py` |
| Year-only date | Convert to `YYYY-01` with lower confidence and warning. | `normalize/date_normalizer.py` |
| Unknown date | Return null with warning. | `normalize/date_normalizer.py` |
| Skill alias | Dict lookup, for example `js` -> `JavaScript`. | `normalize/skill_normalizer.py` |
| Skill typo | Fuzzy match against canonical skills with threshold 85. | `normalize/skill_normalizer.py` |
| Unknown skill | Keep title-cased value with lower confidence. | `normalize/skill_normalizer.py` |
| Same skill from multiple sources | Merge once, record all sources, boost confidence. | `merge/conflict_resolver.py` |
| Same person across records | Email exact -> URL exact -> phone exact -> composite score. | `merge/identity_resolver.py` |
| Possible duplicate | Score 0.50-0.75 creates a duplicate warning, no auto-merge. | `merge/identity_resolver.py` |
| Config missing `fields` | Fail config validation before projection. | `project/config_validator.py` |
| Invalid config type | Fail config validation with field index and reason. | `project/config_validator.py` |
| Invalid `from` path | Safe resolver returns `MISSING`; apply `on_missing`. | `project/path_resolver.py` |
| `emails[0]` with empty emails | Return `MISSING`; apply `null`, `omit`, or `error`. | `project/path_resolver.py` |
| `skills[].name` with empty skills | Return empty list, not missing. | `project/path_resolver.py` |
| Type mismatch after projection | Add warning or fail validation depending on strictness. | `validate/output_validator.py` |

## 14. CLI Plan

CLI should be thin and simple.

Example commands:

```bash
python main.py \
  --csv ./data/sample_candidate.csv \
  --resume ./data/sample_resume.pdf \
  --github johndoe \
  --notes ./data/sample_notes.txt \
  --config ./configs/custom_schema.json \
  --output ./results/output.json
```

Minimum viable command:

```bash
python main.py \
  --csv ./data/sample_candidate.csv \
  --github johndoe \
  --output ./results/output.json
```

Rules:

- `--config` is optional; default schema is used if missing.
- `--output` is optional; print JSON to stdout if missing.
- At least one structured and one unstructured source should be provided.
- Failed optional sources should appear in `pipeline_meta.sources_failed`.
- The run should still succeed if at least the minimum valid source requirement is met.

## 15. Build Phases

### Phase 1: Foundation

Deliverables:

- `FieldResult`
- `SourceResult`
- Canonical schema defaults
- Shared pre-flight source checks
- Basic warnings/error model

Definition of done:

- A missing source path returns a failed `SourceResult`.
- No loader crashes the program for normal bad input.

### Phase 2: CSV End-to-End

Deliverables:

- CSV loader
- CSV extractor
- Email/name/phone/location normalizers
- Basic canonical record creation
- CLI that can run CSV-only for development

Definition of done:

- A sample CSV row becomes a partial canonical source record.
- Bad CSV rows are skipped with warnings.

### Phase 3: Merge, Confidence, and Provenance

Deliverables:

- Conflict resolver
- Confidence engine
- Provenance builder
- Canonical merged profile

Definition of done:

- Multiple source-shaped records can merge into one canonical profile.
- Each merged field has source, method, and confidence.

### Phase 4: Projection Layer

Deliverables:

- Config validator
- Safe path resolver
- Projector
- Output validator
- `default_schema.json`
- `custom_schema.json`

Definition of done:

- `emails[0]` can become `primary_email`.
- `skills[].name` can become a string array.
- `on_missing` works for `null`, `omit`, and `error`.
- Output validates after projection.

### Phase 5: GitHub Source

Deliverables:

- GitHub loader with retry/rate-limit handling
- GitHub extractor
- Repo language skill inference

Definition of done:

- A GitHub username adds links, headline, location, and inferred skills.
- 404/rate-limit/org profiles fail gracefully.

### Phase 6: Resume PDF and Recruiter Notes

Deliverables:

- PDF text extraction
- Deterministic resume extractor using regex/rules
- Shared Gemini Flash wrapper for notes only
- Notes extractor
- JSON validation for notes LLM output

Definition of done:

- Resume parsing uses no LLM.
- Resume extraction returns partial fields plus warnings when rules are uncertain.
- Notes LLM calls use `temperature=0`.
- Invalid notes JSON is retried once.
- Bad notes LLM output fails only the notes source.

### Phase 7: Tests and Gold Profile

Deliverables:

- Unit tests for normalizers
- Unit tests for merge/confidence
- Unit tests for projection/config twist
- End-to-end test
- `gold_profile.json`

Definition of done:

- Test suite covers at least one edge case from each major layer.
- End-to-end output matches expected gold profile for sample inputs.

### Phase 8: Submission Package

Deliverables:

- README with exact run commands
- One-page design PDF
- Sample input files
- Sample output JSON
- Tests
- Short demo video script

Definition of done:

- A reviewer can clone the repo, install dependencies, run one command, and see default plus custom-config output.

## 16. Test Plan

### Normalizer Tests

- Phone with country code normalizes to E.164.
- Phone without country code uses hint country.
- Garbage phone returns null/warning.
- Email lowercases and deduplicates.
- Invalid email is discarded.
- `Present` date becomes null.
- Known date formats become `YYYY-MM`.
- Year-only date becomes `YYYY-01` with warning.
- Skill alias maps to canonical skill.
- Skill typo fuzzy-matches.
- Unknown skill is kept with lower confidence.

### Merge Tests

- Name conflict resolves by fuzzy group and source priority.
- Emails merge all valid unique values.
- Skills merge all canonical skills and track sources.
- Confidence formula returns expected values.
- Provenance exists for important fields.

### Projection Tests

- Simple path resolution works.
- Nested path resolution works.
- Array index resolution works.
- Array map resolution works.
- `on_missing="null"` includes null.
- `on_missing="omit"` skips key.
- `on_missing="error"` raises clear error.
- Default value is applied.
- Invalid config fails fast.

### End-to-End Tests

- Full pipeline with sample sources produces valid JSON.
- Pipeline works with one missing optional source.
- Pipeline emits default output.
- Pipeline emits custom config output.
- Output matches `gold_profile.json`.

## 17. README Plan

README should include:

1. Problem summary in simple words.
2. Architecture diagram: `Ingest -> Extract -> Normalize -> Merge -> Project -> Validate`.
3. Source choices and why they were chosen.
4. How to install dependencies.
5. How to run default output.
6. How to run custom config output.
7. How to run tests.
8. Explanation of confidence formula.
9. Explanation of projection/config twist.
10. Edge cases handled.
11. Assumptions and descoped items.

## 18. One-Page Design PDF Structure

Use this structure for the required PDF:

1. Header: project title, name, email.
2. Problem summary: messy candidate data -> one trusted profile.
3. Pipeline: ingest, extract, normalize, merge, project, validate.
4. Sources and methods table.
5. Canonical schema and normalized formats.
6. Merge/conflict policy and confidence formula.
7. Runtime config projection design.
8. Edge cases handled.
9. What is deliberately left out under time pressure.

## 19. Demo Video Script

Recommended 2-minute flow:

1. Show repo structure briefly.
2. Run the pipeline with sample inputs and default schema.
3. Open the output JSON and show `csv`, `resume`, `github`, `notes`, `merged`, `projected`, and `pipeline_meta`.
4. Run again with custom config.
5. Show how `primary_email`, `phone`, and `skills[].name` are projected.
6. Explain one design decision: canonical record separated from projection layer.
7. Explain one edge case: missing/bad source returns `SourceResult` and pipeline continues.

## 20. Deliberately Descoped Items

These should be mentioned honestly in README/design:

- LinkedIn scraping is not implemented because it is brittle and may violate terms of service.
- Full web UI is not implemented because the problem says a CLI is sufficient.
- Email MX/DNS validation is not implemented because it adds network dependency and slows scale.
- A full custom query language for config paths is not implemented; only required path forms are supported.
- Manual review workflow for ambiguous duplicates is not implemented; ambiguous cases are flagged in output.

## 21. Final Success Criteria

The project is successful when:

- It runs end-to-end from CLI.
- It supports at least one structured and one unstructured source.
- It produces schema-valid default JSON.
- It produces schema-valid custom-config JSON.
- It normalizes phones, emails, dates, locations, and skills.
- It merges across sources with provenance and confidence.
- It handles missing or garbage inputs without crashing.
- It includes tests for normalizers, merge logic, projection, and end-to-end behavior.
- The README explains how to run everything.
- The one-page design PDF explains the reasoning clearly.

## 22. Issue Audit and Remaining Risks

### Confirmed Fixes

| Issue | Resolution in This Plan |
|---|---|
| LLM usage contradiction | Resume PDF uses deterministic `pdfminer.six` plus regex/rules. LLM is used only for recruiter notes. |
| GitHub missing from plan | GitHub has its own source section, loader/extractor phase, API mapping, retry/rate-limit rules, and merge priority. |
| Output shape only merged JSON | Final output keeps `csv`, `resume`, `github`, and `notes` source JSONs before `merged` and `projected`. |
| Skill normalization too simple | Skills use dict lookup, fuzzy matching, title-case fallback, deduplication, source tracking, and confidence boosts. |
| Confidence too simple | Confidence uses `source_weight * extraction_weight * agreement_weight * conflict_penalty`. |
| `on_missing="error"` missing | Projection layer explicitly supports `null`, `omit`, and `error`. Tests must cover all three. |

### Other Issues to Watch

| Risk | Why It Matters | Mitigation |
|---|---|---|
| Resume parsing with rules can miss complex layouts | Deterministic parsing is safer but less flexible than an LLM. | Be conservative: extract high-confidence emails, phones, links, skills, dates, and section-based experience only. Warn instead of guessing. |
| GitHub requires network access | API failures, rate limits, or no public email can reduce completeness. | Treat GitHub as optional; retry safely; record failures in `pipeline_meta`. |
| GitHub languages are inferred skills | A repo language does not always mean candidate proficiency. | Mark method as `inferred` and assign lower confidence. |
| Notes LLM is still probabilistic in practice | `temperature=0` helps, but hosted models can still vary. | Keep the prompt fixed, validate JSON, retry once, and never let notes override stronger sources unless confidence supports it. |
| Config path language can grow too large | A full query language is scope creep. | Support only required path forms: simple, nested, indexed, array-map, and nested array index. |
| Secrets/API keys in repo | Notes LLM may require an API key. | Read keys from environment variables and document setup. Never commit secrets. |
| Overbuilding UI | The assignment says CLI is enough. | Build CLI first; skip UI unless everything else is complete. |
