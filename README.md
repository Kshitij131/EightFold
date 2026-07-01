# EightFold Candidate Profile Pipeline 

> **Deterministic Candidate Transformer**

A production-ready data engineering pipeline designed to ingest, extract, normalize, and merge unstructured candidate data (Resumes, GitHub, Recruiter Notes, and CSVs) into a unified, deterministic canonical schema. 

This tool serves as a robust CLI application that leverages large language models (Gemini) as primary extractors with resilient regex fallbacks, deterministic merge conflict resolution, and dynamic schema projection.

---

## Features

- **Multi-Source Ingestion**: Unifies Candidate CSVs, PDF Resumes, GitHub profiles, and Recruiter Notes.
- **LLM-First Extraction**: Uses `google-genai` and Gemini Flash to parse unstructured data into strictly typed Pydantic models.
- **Resilient Normalization**: Implements Fuzzy Matching and Dictionary Lookups for skills, locations, and dates.
- **Deterministic Merge Engine**: Resolves data conflicts securely using source priority weights and intelligent confidence scoring.
- **Full Provenance Tracking**: Tracks exactly where every field originated and records extraction methodology.
- **Dynamic Schema Projection**: Configurable JSON layer to project the canonical schema into any downstream ATS/CRM format.
- **Beautiful CLI Experience**: Vibrant UI powered by `rich` featuring sequential progress indicators, performance metrics, and graceful error handling.

---

## Architecture

      Multi-Source Candidate Data
 (CSV • Resume • GitHub • Notes)
                 │
                 ▼
        Extraction Pipeline
                 │
                 ▼
      Normalization Engine
                 │
                 ▼
 Merge & Conflict Resolution
                 │
                 ▼
 Confidence & Provenance
                 │
                 ▼
   Canonical Candidate Profile
                 │
                 ▼
 Configurable Projection Layer
                 │
                 ▼
      Structured JSON Output

### Pipeline Stages
1. **Ingest**: Adapters load raw data streams (PDF parsing, API fetching).
2. **Extract**: Normalizes data into `SourceResult` models using specific rules (or LLM parsing).
3. **Normalize**: Standardizes dates, phone numbers (E.164), and deduplicates skills via Fuzzy Match.
4. **Merge**: Aggregates properties, handles collisions using a deterministic strategy, and calculates Confidence.
5. **Project**: Transforms the canonical record into a mapped output based on a JSON config.
6. **Validate**: Ensures the final result adheres to the requested JSON schema.

---

## Installation

1. **Clone the repository:**
   ```bash
   git clone https://github.com/yourusername/eightfold-pipeline.git
   cd eightfold-pipeline
   ```

2. **Set up the virtual environment:**
   ```bash
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   ```

3. **Set Environment Variables:**
   ```bash
   export GEMINI_API_KEY="your_api_key_here"
   ```

---

## CLI Usage

The CLI is designed to be fully automatable and highly descriptive.

### Minimum Viable Run
```bash
python main.py --csv ./data/filename.csv --notes ./data/filename.txt
```

### Full Interactive Run
```bash
python main.py \
  --csv ./data/filename.csv \
  --resume ./data/resume_filename.pdf \
  --github username \
  --config ./configs/custom_schema.json \
  --show-summary \
  --show-metrics
```

### CLI Options

- `--csv <path>`: Required. Primary identifier record.
- `--resume <path>`: Optional. Candidate PDF resume.
- `--github <username>`: Optional. GitHub username for API fetch.
- `--notes <path>`: Optional. Unstructured recruiter notes.
- `--config <path>`: Runtime projection schema configuration.
- `--output <path>`: Path to write the final JSON.

**UX Flags:**
- `--show-summary`: Displays the final execution results table.
- `--show-output`: Displays a syntax-highlighted preview of the output JSON.
- `--show-provenance`: Displays the exact tracking of data sources.
- `--show-metrics`: Displays the execution timings for each pipeline phase.
- `--verbose`: Enables DEBUG logging and Rich tracebacks.
- `--quiet`: Suppresses all visual UI elements for clean piping.
- `--no-color`: Disables terminal colors.

---

## Configuration

### Runtime Projection Config
You can map the canonical output to match external ATS systems at runtime without rewriting code. Create a `schema.json`:

```json
{
  "fields": [
    {"path": "candidate_id", "type": "string", "required": true},
    {"path": "full_name", "output_key": "candidate_name", "type": "string"},
    {"path": "emails[0]", "output_key": "primary_email", "type": "string"}
  ],
  "include_confidence": true,
  "on_missing": "omit"
}
```

### Merge Strategy
When sources conflict (e.g., both CSV and Resume provide a phone number), the **Identity Resolver** uses deterministic weighting:
1. `csv` (Score: 100) - Source of truth for contacts.
2. `resume` (Score: 80) - Primary source for experience.
3. `github` (Score: 60) - Primary source for code links.
4. `notes` (Score: 40) - Fallback for unstructured skills.

### Confidence Strategy
Every extracted field starts with a baseline confidence (e.g., `1.0` for structured CSV, `0.75` for LLM). The **Confidence Engine**:
- **Boosts** confidence when multiple independent sources agree on a value (e.g., Resume + GitHub both list "Python").
- **Penalizes** confidence when sources conflict (e.g., CSV and Resume list different locations).

### Data Provenance
Every field is tracked down to its origin.
```json
"provenance": [
  {
    "field": "phones",
    "source": "csv",
    "method": "structured_field",
    "confidence": 0.85
  }
]
```

---

## Supported Edge Cases
- **Missing Gemini API Key**: Fails gracefully from LLM extraction to RegEx contact parsing.
- **Invalid Projection Paths**: Safely resolves out-of-bounds arrays (e.g. `emails[5]`) into `null`.
- **Malformed Resumes**: Extracts raw text blocks even if PDF formatting is corrupted.
- **Dirty Skill Strings**: Normalizes `"React.js (Senior)"` to canonical `"React"`.

---

## Tests

The project features a comprehensive `pytest` suite ensuring 100% reliability in data extraction, normalization, merging, and CLI functionality.

```bash
pytest tests/ -v
```

---

## Design Decisions
- **Why Google GenAI?** The new SDK provides strictly typed Pydantic Schema outputs, eliminating the need for brittle regex parsing on resume text blocks.
- **Why Rich?** It provides instant, out-of-the-box UI elements that dramatically improve developer experience without complicating pipeline logic.
- **Why Two-Step Projection?** Keeping the canonical schema strictly decoupled from output formats ensures the core pipeline logic never has to change when client requirements shift.

## Known Limitations
- The GitHub extractor uses the public unauthenticated API and is subject to rate limiting.
- Complex tabular data embedded as images inside PDFs cannot be parsed (requires OCR).

## Future Improvements
- **OCR Support**: Implement `pytesseract` to parse scanned PDFs.
- **Async Extraction**: Make the `extract` layer fully asynchronous for simultaneous API fetches.
- **Web UI**: Attach a FastAPI/Streamlit frontend to visualize pipeline results in the browser.
