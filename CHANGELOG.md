# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project follows semantic versioning where practical.

## [0.8.0] - 2026-12-11

This release makes the SDK fail closed end to end. It contains breaking changes.

### Breaking

- **Evidence defaults to unproven.** Every `ValidationEvidence` check now defaults to `0.0` and `timestamp_verified` to `False` (previously most checks defaulted to `1.0` and the timestamp to verified). `ReliabilityMetadata` built by hand, and metadata restored from SQL columns without the relevant columns, also default to an unverified timestamp and zero evidence. Templates no longer imply a verified timestamp. *Migration:* set every check your validators established explicitly, and pass `timestamp_verified=True` when it is verified.
- **Values are sealed.** `ReliableData.value` is removed. Use `data.resolve(policy, profile)` (or `policy.resolve(data, profile)`), which returns the value only when the record passes with verified evidence, or `data.unchecked_value()` for audit, quarantine, and storage. `ReliableData(value=..., reliability=...)`, `model_dump()`, and `model_validate()` still carry `value`.
- **`ReliabilityPolicy.resolve()` requires a profile** (passing `None` raises `TypeError`). It re-derives the score from the evidence and checks the value against its trace hash before releasing it. `allows`, `filter`, `trusted_records`, and `filter_reliable_df` take the stored score as given unless a profile is passed.
- **Custom scanner weights get their own profile version.** `ReliabilityScanner(weights=...)` with weights different from the profile's labels records `<version>+weights-<hash>`, so they verify against `scanner.profile` and not against the unmodified profile.
- **`ReliableData` requires `value`** during validation; a payload without it is rejected instead of defaulting to `None`.
- **The minimum supported pydantic version is 2.5** (NaN validation failed on earlier 2.x releases).
- **Reference evidence establishes consistency.** `evidence_from_reference_comparison()` sets consistency and anomaly evidence from the comparison unless the base set them explicitly, in which case they are only lowered, as before.
- CLI per-record decisions now verify evidence under the scan profile and include `evidence_passed`.

### Added

- `verify_metadata(metadata, profile)` and `ReliabilityPolicy.assess(meta, profile)`: re-derive the score, tier, timestamp flag, and evidence hash from the evidence snapshot and reject mismatches. Decisions report `evidence_passed` (`None` when no profile was given). `allows`, `filter`, `trusted_records`, and `filter_reliable_df` accept an optional profile.
- Dataset-level fail-closed gates in `data_reliability.dataset`. `DatasetRequirement` declares a per-record policy, the scoring profile, the minimum number (and optional share) of accepted records, and a purpose. `require_reliable_dataset()` returns accepted records or raises `InsufficientReliableDataError`. `assess_dataset()` reports without raising and returns `RejectedRecord` entries with the gates each record failed. `summarize_metadata()` and `DatasetTally` count in a single streaming pass.
- Dataset gates always re-derive scores, reject values whose trace hash no longer matches (in `assess_dataset()`), treat an empty dataset as insufficient, and refuse to run if the requirement's copied policy or profile was modified.
- `DatasetReport` with counts, unrounded acceptance rate, tier composition, failed gates, an `accepted_set_hash` over the accepted records' trace and evidence hashes, and fingerprints with their format version; `report_to_document()` for archiving.
- `ReliabilityPolicy.fingerprint()` and `DatasetRequirement.fingerprint()`: SHA-256 hashes over a versioned canonical form. The requirement fingerprint covers every field, including the full profile and `purpose`.
- `ValidationEvidence.unverified()`: like `ValidationEvidence()` but rejects unknown field names.
- CLI `--minimum-accepted`, `--minimum-acceptance-rate`, `--report`, and `--accepted-output`. Existing output files are removed when a run starts, so a failed or crashed run never leaves earlier results behind; the accepted-records file is written atomically only when the requirement is met, and the report afterwards, also atomically. Output paths must differ from the input and from each other. Exit status `3` means the requirement was not met; invalid dataset options exit with status `2`.
- Decision SQL columns include `evidence_passed`.
- New documentation: Goal and Principles (including remaining gaps), Dataset Gates, and the Dataset Gates API reference.

### Changed

- Scoring weights, tier criteria, trace hashes, and evidence hashes for identical evidence are unchanged.
- Examples verify evidence under the profile and use explicit evidence; the FastAPI example also checks the submitted value against its trace hash.
- README links are absolute so they work on PyPI.
- Documentation: corrected the scan output list in Concepts, and linked the new pages from the README, home page, and navigation.

## [0.7.1] - 2026-09-30

### Fixed

- Failed explicit integrity checks and missing required fields now reject independently of score and tier, including after SQL/document storage.
- Policy evaluation rejects malformed stored check flags instead of treating truthy values as valid outcomes.
- Scanner reference validation detects altered error and agreement-score values.

### Changed

- Routine scoring avoids building explanation dictionaries and redundantly calculating confidence; score breakdown remains available explicitly.
- Evidence snapshots include optional required-field and integrity outcomes; decision exports include `validation_passed`. New evidence hashes reflect the additional fields. Existing snapshots retain their previous behavior when these checks are absent.

## [0.7.0] - 2026-09-25

### Added

- Direct `scan(references=...)` ingestion and CLI `--references`, `--require-reference-checks`, and `--fail-on-rejection` options for streaming quality gates.
- Optional `require_reference_checks` policy gate rejecting missing or failed reference evidence independently of score and tier.
- Structured reference comparison results in evidence snapshots and reference gate results in decision exports.

### Fixed

- Missing or invalid observations are rejected with reference diagnostics while subsequent streamed records continue.
- Template overrides now undergo validation instead of bypassing numeric constraints.
- Scanner reference gates reject comparisons reused for different observations and claimed passes without comparison records.
- Successful HMAC verification no longer overrides a failed trace-hash check.
- Failed reference comparisons can no longer be diluted by successful fields when converted to evidence, or erased by later successful comparisons.
- Non-finite reference inputs, negative/non-finite weights, and non-finite tier thresholds are rejected.
- Reference evidence no longer defaults provenance, schema compliance, or metadata quality to perfect scores when no base is supplied.

### Changed

- Publishing now requires a matching version tag and passing tests before building and uploading distributions.
- Scans without evidence start at zero reliability with an unverified timestamp. Known reference failures always reject; the reference-policy option additionally rejects missing checks.
- Quick start now demonstrates predefined reference checks; scientific guidance distinguishes heuristic scores from probabilities and measurement uncertainty.
- Evidence snapshots and hashes include new reference fields. Recompute evidence hashes with the matching SDK version; existing stored hashes are not rewritten.

## [0.6.1] - 2026-07-01

### Added

- Reference and ground-truth comparison helpers through `ReferenceValue`, `compare_to_reference()`, `compare_to_references()`, and `evidence_from_reference_comparison()`.
- Aggregated reference quality evidence for multi-field records, mapping predefined reference checks into consistency and anomaly-detection evidence.
- Documentation for scientific use, value-quality checks, and the distinction between payload integrity and measurement quality.

## [0.6.0] - 2026-07-01

### Added

- Score explainability through `ReliabilityScanner.score_breakdown()`.
- Evidence hashes, evidence snapshots, evidence confidence, and uncertainty metadata on scored records.
- SQL and document audit exports for policy decisions through `decision_to_columns()` and `decision_to_document()`.
- Expanded SQL reliability metadata columns for evidence hash, evidence snapshot, confidence, and uncertainty.
- `dri` CLI for scanning JSON and JSONL records.
- Quarantine workflow and external data-quality mapping examples.
- Golden profile tests for default, scientific, and climate-record tier behavior.
- Dependency review workflow for pull requests.
- GitHub artifact attestations for release distributions.
- Documentation for custom profiles, score breakdowns, quarantine workflows, CLI usage, and release provenance.

### Changed

- Updated packaging metadata to include explicit license files with the current setuptools backend baseline.
- Hardened GitHub Actions permissions to least-privilege read access where possible.
- Improved SQL boolean restoration for common database string values.

## [0.5.0] - 2026-06-30

### Added

- Evidence templates for verified sensors, trusted APIs, cleaned datasets, user submissions, historical records, and climate station observations.
- Template registry helpers for creating `ValidationEvidence` without hand-tuning every score.

## [0.4.0] - 2026-06-30

### Added

- Profile name and version metadata on each scored record.
- HMAC-SHA256 signature helpers for authenticated payload verification.
- Batch and streaming row scanning helpers for larger datasets.
- SQL DDL helpers for SQLite, PostgreSQL, MySQL, and DuckDB reliability columns.
- Optional extras for PostgreSQL, MySQL, DuckDB, MongoDB, Polars, and PyArrow integrations.
- Integration tests for SQL rows, document metadata, DataFrames, row dictionaries, and sequence payloads.

## [0.3.0] - 2026-06-30

### Added

- Explicit tier criteria through `TierCriterion` and `ReliabilityProfile`.
- Default, scientific, and climate-record reliability profiles.
- Tier evaluation diagnostics showing which score or evidence thresholds failed.
- Climate-record scoring criteria for calibrated instruments, provenance, metadata quality, consistency, and anomaly checks.
- Structured `ReliabilityDecision` results for policy audits.
- Driver-neutral database helpers for SQL columns and document-store metadata.

### Changed

- Treat `pandas`, `fastapi`, and `uvicorn` as optional extras so the base package remains a small SDK install.

## [0.2.0] - 2026-06-30

### Added

- Reliability scanning engine for computing scores from validation evidence.
- Automatic trust-tier assignment from score and verification signals.
- Trace hash computation and verification support.
- `ReliableData` wrapper and policy resolution helper.
- Typed API documentation for the scanning engine.

## [0.1.0] - 2026-06-30

### Added

- Initial Data Reliability Index package.
- Pydantic reliability metadata and policy models.
- Pandas filtering helper.
- FastAPI ingestion example.
- MkDocs documentation.
- GitHub repository metadata and CI.
