"""Project-wide constants: source identifiers, extraction methods, trust
weights, and small canonicalization tables.

Everything that more than one module needs to agree on lives here so the
pipeline has a single source of truth. Parsers reference the SOURCE_* names,
the merger uses SOURCE_TRUST + FIELD_WEIGHTS for confidence, and the
normalizers use the alias/lookup tables.
"""

from __future__ import annotations

from typing import Dict, List

# --------------------------------------------------------------------------- #
# Source identifiers
# --------------------------------------------------------------------------- #
# Structured
SOURCE_ATS = "ats"
SOURCE_RECRUITER_CSV = "recruiter_csv"

# Unstructured
SOURCE_GITHUB = "github"
SOURCE_LINKEDIN = "linkedin"
SOURCE_RESUME = "resume"
SOURCE_RECRUITER_NOTES = "recruiter_notes"

ALL_SOURCES: List[str] = [
    SOURCE_ATS,
    SOURCE_RECRUITER_CSV,
    SOURCE_GITHUB,
    SOURCE_LINKEDIN,
    SOURCE_RESUME,
    SOURCE_RECRUITER_NOTES,
]

# Sources this build actually implements (kept narrow on purpose).
ENABLED_SOURCES: List[str] = [
    SOURCE_ATS,             # structured
    SOURCE_GITHUB,          # unstructured
    SOURCE_RECRUITER_NOTES, # unstructured
]

# --------------------------------------------------------------------------- #
# Extraction methods (recorded in provenance so output is auditable)
# --------------------------------------------------------------------------- #
METHOD_DIRECT = "direct_field"   # value copied straight out of a structured field
METHOD_API = "api"               # value returned by an external API (e.g. GitHub)
METHOD_REGEX = "regex"           # value pulled from free text by a pattern
METHOD_HEURISTIC = "heuristic"   # value derived by a rule of thumb
METHOD_INFERENCE = "inference"   # value computed/derived from other values

ALL_METHODS: List[str] = [
    METHOD_DIRECT,
    METHOD_API,
    METHOD_REGEX,
    METHOD_HEURISTIC,
    METHOD_INFERENCE,
]

# --------------------------------------------------------------------------- #
# Trust weights
# --------------------------------------------------------------------------- #
# How much we trust each source in the abstract (0..1). Structured/HR-owned
# data ranks above scraped or free-text data. Used as the base term in
# confidence scoring; "wrong-but-confident" is the thing we most want to avoid,
# so free-text notes are deliberately low.
SOURCE_TRUST: Dict[str, float] = {
    SOURCE_ATS: 0.90,
    SOURCE_RECRUITER_CSV: 0.85,
    SOURCE_LINKEDIN: 0.80,
    SOURCE_GITHUB: 0.75,
    SOURCE_RESUME: 0.70,
    SOURCE_RECRUITER_NOTES: 0.50,
}
DEFAULT_SOURCE_TRUST = 0.50

# How much we trust the extraction method itself (0..1). A direct field read is
# more reliable than something scraped out of prose with a regex.
METHOD_TRUST: Dict[str, float] = {
    METHOD_DIRECT: 1.00,
    METHOD_API: 0.95,
    METHOD_INFERENCE: 0.80,
    METHOD_REGEX: 0.70,
    METHOD_HEURISTIC: 0.60,
}
DEFAULT_METHOD_TRUST = 0.60

# Relative importance of each canonical field when computing overall_confidence.
# Identity fields matter most; soft/derived fields matter least.
FIELD_WEIGHTS: Dict[str, float] = {
    "full_name": 1.0,
    "emails": 1.0,
    "phones": 0.8,
    "location": 0.6,
    "links": 0.5,
    "headline": 0.4,
    "years_experience": 0.6,
    "skills": 0.7,
    "experience": 0.8,
    "education": 0.6,
}

# --------------------------------------------------------------------------- #
# Skill canonicalization
# --------------------------------------------------------------------------- #
# lowercased alias -> canonical display name. Normalizer lowercases + strips
# before lookup, so keys here must be lowercase.
SKILL_ALIASES: Dict[str, str] = {
    "js": "JavaScript",
    "javascript": "JavaScript",
    "node": "Node.js",
    "node.js": "Node.js",
    "nodejs": "Node.js",
    "ts": "TypeScript",
    "typescript": "TypeScript",
    "py": "Python",
    "python": "Python",
    "python3": "Python",
    "golang": "Go",
    "go": "Go",
    "c++": "C++",
    "cpp": "C++",
    "c#": "C#",
    "csharp": "C#",
    "react": "React",
    "react.js": "React",
    "reactjs": "React",
    "next": "Next.js",
    "next.js": "Next.js",
    "nextjs": "Next.js",
    "postgres": "PostgreSQL",
    "postgresql": "PostgreSQL",
    "psql": "PostgreSQL",
    "mongo": "MongoDB",
    "mongodb": "MongoDB",
    "k8s": "Kubernetes",
    "kubernetes": "Kubernetes",
    "docker": "Docker",
    "aws": "AWS",
    "gcp": "Google Cloud",
    "google cloud": "Google Cloud",
    "azure": "Azure",
    "ml": "Machine Learning",
    "machine learning": "Machine Learning",
    "dl": "Deep Learning",
    "deep learning": "Deep Learning",
    "nlp": "NLP",
    "tf": "TensorFlow",
    "tensorflow": "TensorFlow",
    "pytorch": "PyTorch",
    "torch": "PyTorch",
    "sql": "SQL",
    "rest": "REST",
    "graphql": "GraphQL",
    "html": "HTML",
    "css": "CSS",
    "java": "Java",
    "rust": "Rust",
}

# --------------------------------------------------------------------------- #
# Location canonicalization (ISO-3166 alpha-2)
# --------------------------------------------------------------------------- #
# lowercased country name/alias -> ISO-3166 alpha-2. Small by design; extend
# as sample data demands.
COUNTRY_TO_ISO: Dict[str, str] = {
    "united states": "US",
    "united states of america": "US",
    "usa": "US",
    "us": "US",
    "u.s.": "US",
    "u.s.a.": "US",
    "america": "US",
    "united kingdom": "GB",
    "uk": "GB",
    "u.k.": "GB",
    "great britain": "GB",
    "england": "GB",
    "india": "IN",
    "canada": "CA",
    "germany": "DE",
    "france": "FR",
    "spain": "ES",
    "italy": "IT",
    "netherlands": "NL",
    "ireland": "IE",
    "australia": "AU",
    "singapore": "SG",
    "japan": "JP",
    "china": "CN",
    "brazil": "BR",
    "mexico": "MX",
}

# Already-valid ISO alpha-2 codes (so we can pass them through untouched).
ISO_ALPHA2_CODES = set(COUNTRY_TO_ISO.values())
