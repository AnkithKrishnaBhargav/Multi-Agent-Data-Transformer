# Multi-Source Candidate Data Transformer

Turns messy candidate data from several sources into **one clean, canonical
profile** per candidate — normalized, deduplicated, with full provenance and a
confidence score on every value. Wrong-but-confident is treated as worse than
honestly-empty.

## Sources implemented

| Group        | Source             | Notes                                            |
|--------------|--------------------|--------------------------------------------------|
| Structured   | **ATS JSON blob**  | Own field names that don't match the schema      |
| Unstructured | **GitHub profile** | Public API (name, bio, location, repos/languages)|
| Unstructured | **Recruiter notes**| Free `.txt` — emails/phones/skills via patterns  |

## Pipeline

```
detect -> extract (parse) -> normalize -> merge -> confidence -> project -> validate
```

- **parsers/** map each raw source into a *partial* canonical record + provenance
- **normalizers/** standardize phones (E.164), dates (YYYY-MM), location (ISO-3166 alpha-2), skills (canonical names)
- **merger/** matches the partials into one record, resolves conflicts, dedupes, and scores confidence
- **projection/** applies a runtime output config (field selection) and validates the result

## Canonical record

See `models/canonical_schema.py`. Every parser emits this exact shape so the
rest of the pipeline never cares which source a value came from.

## Run

```bash
pip install -r requirements.txt

# Full canonical profile (prints JSON to stdout, logs to stderr)
python -m app.main --sources sample_inputs/sources.json --config default

# Other runtime configs
python -m app.main --sources sample_inputs/sources.json --config contact_card
python -m app.main --sources sample_inputs/sources.json --config high_confidence_skills

# Write to a file as well as stdout
python -m app.main --sources sample_inputs/sources.json --config default --out out.json
```

CLI flags: `--sources` (required, run manifest) · `--config` (defaults to the
config file's `active`) · `--config-file` · `--out` · `--compact` · `--quiet`.
Exit codes: `0` success · `1` validation failure · `2` operator error (bad
manifest/config). The GitHub source runs **offline** from the cached fixture in
`sample_inputs/`; with no cache it falls back to the live GitHub API.

## Tests

```bash
pip install -r requirements.txt   # includes pytest
python -m pytest -q
```

Covers normalizers (incl. the `CA` = California-not-Canada edge case), each
parser's happy path + graceful degradation, conflict resolution, fuzzy company
dedup, corroboration-based confidence, projection/validation, and an end-to-end
pipeline run.

## Outputs

Pre-generated outputs for the sample candidate live in `sample_outputs/`:
`alex_johnson_default.json`, `alex_johnson_contact_card.json`,
`alex_johnson_high_confidence_skills.json`.

## Output configs

`config/output_config.json` defines named output shapes (projection + validation):

- `default` — full profile with provenance + confidence
- `contact_card` — lean contact-only view
- `high_confidence_skills` — only skills above a confidence threshold

## Layout

```
candidate-transformer/
  app/            # CLI / orchestration
  parsers/        # ats, github, recruiter_notes
  normalizers/    # phone, skill, date, location
  merger/         # resolver, confidence
  projection/     # projector, validator
  models/         # canonical_schema
  utils/          # constants, ids, provenance
  config/         # output_config.json
  sample_inputs/  # ats + github + notes for one candidate
  sample_outputs/
  tests/
```
