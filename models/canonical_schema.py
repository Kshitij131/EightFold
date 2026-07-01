"""
Canonical schema definition, constants, and factory functions.

This module defines the single source-of-truth shape for every candidate
record in the pipeline.  All source extractors must output data that fits
into this shape (with nulls / empty lists for missing fields).
"""

from __future__ import annotations

from typing import Any

# ---------------------------------------------------------------------------
# Confidence / Weight Constants
# ---------------------------------------------------------------------------

SOURCE_WEIGHTS: dict[str, float] = {
    "resume": 0.90,
    "csv": 0.85,
    "ats_json": 0.80,
    "linkedin": 0.75,
    "github": 0.70,
    "recruiter_notes": 0.60,
}

EXTRACTION_WEIGHTS: dict[str, float] = {
    "structured_field": 1.00,
    "dict_lookup": 1.00,
    "regex_extract": 0.95,
    "fuzzy_match": 0.85,
    "llm_extract": 0.80,
    "inferred": 0.60,
}

# Weights used when computing overall_confidence as a weighted average
# across key fields.
FIELD_CONFIDENCE_WEIGHTS: dict[str, float] = {
    "full_name": 0.20,
    "emails": 0.20,
    "phones": 0.10,
    "skills": 0.20,
    "experience": 0.20,
    "education": 0.10,
}

# ---------------------------------------------------------------------------
# Merge priority orders  (highest trust first)
# ---------------------------------------------------------------------------

MERGE_PRIORITY: dict[str, list[str]] = {
    "full_name": ["resume", "csv", "recruiter_notes", "github"],
    "emails": ["csv", "resume", "recruiter_notes", "github"],
    "phones": ["csv", "resume", "recruiter_notes", "github"],
    "headline": ["resume", "github", "csv", "recruiter_notes"],
    "years_experience": ["resume", "recruiter_notes", "csv", "github"],
    "location": ["csv", "resume", "github", "recruiter_notes"],
    "links.github": ["github", "resume", "csv", "recruiter_notes"],
    "links.portfolio": ["github", "resume", "csv", "recruiter_notes"],
    "links.linkedin": ["resume", "csv", "recruiter_notes", "github"],
    "skills": ["resume", "csv", "recruiter_notes", "github"],  # merge-all
    "experience": ["resume", "recruiter_notes", "csv", "github"],
    "education": ["resume", "recruiter_notes", "csv", "github"],
}

# Fields that use merge-all strategy (union) instead of source-priority.
MERGE_ALL_FIELDS: set[str] = {"emails", "phones", "skills"}


# ---------------------------------------------------------------------------
# Canonical Skill Dictionary + Aliases
# ---------------------------------------------------------------------------

SKILL_ALIASES: dict[str, str] = {
    # JavaScript variants
    "js": "JavaScript",
    "javascript": "JavaScript",
    "es6": "JavaScript",
    "ecmascript": "JavaScript",
    # TypeScript
    "ts": "TypeScript",
    "typescript": "TypeScript",
    # Python
    "python": "Python",
    "python3": "Python",
    "py": "Python",
    # Java
    "java": "Java",
    # C++
    "c++": "C++",
    "cpp": "C++",
    # C#
    "c#": "C#",
    "csharp": "C#",
    # Go
    "go": "Go",
    "golang": "Go",
    # Rust
    "rust": "Rust",
    # Ruby
    "ruby": "Ruby",
    # PHP
    "php": "PHP",
    # Swift
    "swift": "Swift",
    # Kotlin
    "kotlin": "Kotlin",
    # SQL
    "sql": "SQL",
    "mysql": "MySQL",
    "postgresql": "PostgreSQL",
    "postgres": "PostgreSQL",
    # Cloud / DevOps
    "aws": "AWS",
    "amazon web services": "AWS",
    "gcp": "Google Cloud Platform",
    "google cloud": "Google Cloud Platform",
    "azure": "Microsoft Azure",
    "docker": "Docker",
    "kubernetes": "Kubernetes",
    "k8s": "Kubernetes",
    "terraform": "Terraform",
    "ci/cd": "CI/CD",
    "cicd": "CI/CD",
    # Web frameworks
    "react": "React",
    "reactjs": "React",
    "react.js": "React",
    "angular": "Angular",
    "angularjs": "Angular",
    "vue": "Vue.js",
    "vuejs": "Vue.js",
    "vue.js": "Vue.js",
    "nextjs": "Next.js",
    "next.js": "Next.js",
    "django": "Django",
    "flask": "Flask",
    "fastapi": "FastAPI",
    "express": "Express.js",
    "expressjs": "Express.js",
    "express.js": "Express.js",
    "spring": "Spring",
    "spring boot": "Spring Boot",
    "springboot": "Spring Boot",
    "rails": "Ruby on Rails",
    "ruby on rails": "Ruby on Rails",
    # Data / ML
    "ml": "Machine Learning",
    "machine learning": "Machine Learning",
    "deep learning": "Deep Learning",
    "dl": "Deep Learning",
    "tensorflow": "TensorFlow",
    "tf": "TensorFlow",
    "pytorch": "PyTorch",
    "pandas": "Pandas",
    "numpy": "NumPy",
    "scikit-learn": "Scikit-Learn",
    "sklearn": "Scikit-Learn",
    # Databases
    "mongodb": "MongoDB",
    "mongo": "MongoDB",
    "redis": "Redis",
    "elasticsearch": "Elasticsearch",
    "dynamodb": "DynamoDB",
    # Tools / Misc
    "git": "Git",
    "github": "GitHub",
    "linux": "Linux",
    "bash": "Bash",
    "shell": "Shell Scripting",
    "rest": "REST APIs",
    "restful": "REST APIs",
    "graphql": "GraphQL",
    "html": "HTML",
    "css": "CSS",
    "sass": "Sass",
    "scss": "Sass",
    "node": "Node.js",
    "nodejs": "Node.js",
    "node.js": "Node.js",
    "r": "R",
    "scala": "Scala",
    "perl": "Perl",
    "hadoop": "Hadoop",
    "spark": "Apache Spark",
    "apache spark": "Apache Spark",
    "kafka": "Apache Kafka",
    "apache kafka": "Apache Kafka",
    "airflow": "Apache Airflow",
    "apache airflow": "Apache Airflow",
}

# Canonical skill names (the values above, deduplicated).
CANONICAL_SKILLS: set[str] = set(SKILL_ALIASES.values())


# ---------------------------------------------------------------------------
# Country Aliases → ISO-3166 alpha-2
# ---------------------------------------------------------------------------

COUNTRY_ALIASES: dict[str, str] = {
    "united states": "US",
    "usa": "US",
    "u.s.a.": "US",
    "u.s.": "US",
    "us": "US",
    "united states of america": "US",
    "united kingdom": "GB",
    "uk": "GB",
    "england": "GB",
    "great britain": "GB",
    "canada": "CA",
    "india": "IN",
    "germany": "DE",
    "france": "FR",
    "australia": "AU",
    "japan": "JP",
    "china": "CN",
    "brazil": "BR",
    "singapore": "SG",
    "netherlands": "NL",
    "sweden": "SE",
    "switzerland": "CH",
    "israel": "IL",
    "ireland": "IE",
    "south korea": "KR",
    "korea": "KR",
    "new zealand": "NZ",
    "spain": "ES",
    "italy": "IT",
    "mexico": "MX",
    "poland": "PL",
    "portugal": "PT",
    "norway": "NO",
    "denmark": "DK",
    "finland": "FI",
    "belgium": "BE",
    "austria": "AT",
    "czech republic": "CZ",
    "romania": "RO",
    "argentina": "AR",
    "colombia": "CO",
    "chile": "CL",
    "uae": "AE",
    "united arab emirates": "AE",
    "saudi arabia": "SA",
    "south africa": "ZA",
    "nigeria": "NG",
    "kenya": "KE",
    "egypt": "EG",
    "indonesia": "ID",
    "malaysia": "MY",
    "philippines": "PH",
    "vietnam": "VN",
    "thailand": "TH",
    "taiwan": "TW",
    "hong kong": "HK",
    "pakistan": "PK",
    "bangladesh": "BD",
    "ukraine": "UA",
    "russia": "RU",
    "turkey": "TR",
}


# ---------------------------------------------------------------------------
# US State Abbreviations (for location parsing)
# ---------------------------------------------------------------------------

US_STATES: dict[str, str] = {
    "alabama": "AL",
    "alaska": "AK",
    "arizona": "AZ",
    "arkansas": "AR",
    "california": "CA",
    "colorado": "CO",
    "connecticut": "CT",
    "delaware": "DE",
    "florida": "FL",
    "georgia": "GA",
    "hawaii": "HI",
    "idaho": "ID",
    "illinois": "IL",
    "indiana": "IN",
    "iowa": "IA",
    "kansas": "KS",
    "kentucky": "KY",
    "louisiana": "LA",
    "maine": "ME",
    "maryland": "MD",
    "massachusetts": "MA",
    "michigan": "MI",
    "minnesota": "MN",
    "mississippi": "MS",
    "missouri": "MO",
    "montana": "MT",
    "nebraska": "NE",
    "nevada": "NV",
    "new hampshire": "NH",
    "new jersey": "NJ",
    "new mexico": "NM",
    "new york": "NY",
    "north carolina": "NC",
    "north dakota": "ND",
    "ohio": "OH",
    "oklahoma": "OK",
    "oregon": "OR",
    "pennsylvania": "PA",
    "rhode island": "RI",
    "south carolina": "SC",
    "south dakota": "SD",
    "tennessee": "TN",
    "texas": "TX",
    "utah": "UT",
    "vermont": "VT",
    "virginia": "VA",
    "washington": "WA",
    "west virginia": "WV",
    "wisconsin": "WI",
    "wyoming": "WY",
    "district of columbia": "DC",
}

# Reverse lookup: abbreviation → full name
US_STATE_ABBREVS: dict[str, str] = {v: k.title() for k, v in US_STATES.items()}


# ---------------------------------------------------------------------------
# Factory: Empty Canonical Record
# ---------------------------------------------------------------------------


def empty_canonical_record() -> dict[str, Any]:
    """Return a blank canonical candidate record with all fields defaulted."""
    return {
        "candidate_id": None,
        "full_name": None,
        "emails": [],
        "phones": [],
        "location": {
            "city": None,
            "region": None,
            "country": None,
        },
        "links": {
            "linkedin": None,
            "github": None,
            "portfolio": None,
            "other": [],
        },
        "headline": None,
        "years_experience": None,
        "skills": [],
        "experience": [],
        "education": [],
        "provenance": [],
        "overall_confidence": 0.0,
    }


def empty_source_record() -> dict[str, Any]:
    """Return a blank source-level record (same shape as canonical, minus
    merge-only fields like provenance and overall_confidence)."""
    return {
        "full_name": None,
        "emails": [],
        "phones": [],
        "location": {
            "city": None,
            "region": None,
            "country": None,
        },
        "links": {
            "linkedin": None,
            "github": None,
            "portfolio": None,
            "other": [],
        },
        "headline": None,
        "years_experience": None,
        "skills": [],
        "experience": [],
        "education": [],
    }
