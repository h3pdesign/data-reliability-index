# Data Reliability Index

<p align="center">
  <img src="https://raw.githubusercontent.com/h3pdesign/data-reliability-index/main/docs/assets/data-reliability-index-icon.png" alt="Data Reliability Index icon" width="180">
</p>

[![CI](https://github.com/h3pdesign/data-reliability-index/actions/workflows/ci.yml/badge.svg)](https://github.com/h3pdesign/data-reliability-index/actions/workflows/ci.yml)
[![PyPI](https://img.shields.io/pypi/v/data-reliability-index.svg?cacheSeconds=300)](https://pypi.org/project/data-reliability-index/)
[![Python Versions](https://img.shields.io/pypi/pyversions/data-reliability-index.svg)](https://pypi.org/project/data-reliability-index/)
[![License](https://img.shields.io/pypi/l/data-reliability-index.svg)](LICENSE)
[![GitHub Release](https://img.shields.io/github/v/release/h3pdesign/data-reliability-index.svg)](https://github.com/h3pdesign/data-reliability-index/releases)
[![Typed](https://img.shields.io/badge/typed-py.typed-blue.svg)](src/data_reliability/py.typed)

![Data Reliability Index core features infographic](https://raw.githubusercontent.com/h3pdesign/data-reliability-index/main/docs/assets/data-reliability-index-core-features.png)

## The Goal

**A value should not reach a decision, an analysis, or a model unless it carries the evidence for why it can be trusted, that evidence is checked against thresholds declared in advance, and the work stops if too little data passes.** See [Goal and Principles](https://github.com/h3pdesign/data-reliability-index/blob/main/docs/goal.md) for the principles, the limits, and the known gaps.

## Understand the Quality of Your Data Before You Use It

Data Reliability Index is a Python toolkit that helps applications decide whether data meets defined quality requirements before using it in reports, databases, or machine learning.

Imagine you are checking a temperature sensor in a stable water bath. An independent, calibrated reference thermometer reads **21.5 degrees Celsius**, while the sensor being checked reads **21.4 degrees Celsius**. Both measure the same conditions at the same time.

Your test procedure specifies an acceptable difference of **0.2 degrees Celsius**, chosen before inspecting the sensor results. The difference here is 0.1 degrees, so the reading passes this reference check. A reading of 28 degrees would differ by 6.5 degrees and fail. Missing or non-numeric readings are rejected when scanned against the reference too. The reference must apply to the observation: 28 degrees could be perfectly valid in a different environment.

Passing this comparison establishes agreement within the chosen tolerance for that observation. Overall acceptance also depends on your other quality requirements, such as documented provenance and validation history.

It combines these checks with supplied evidence about things such as calibration, source, completeness, and validation history. Each scanned record receives a **score from 0 to 100** and a quality tier. An acceptance policy then produces an accept-or-reject decision with reasons. Failed required checks cannot be hidden by a high overall score.

This is useful for checking sensor readings, filtering data before analysis, preparing machine-learning datasets, and keeping a traceable explanation of why records were accepted or rejected. It can process records individually or continuously as they arrive.

The important limitation: **it assesses data against the references, rules, and evidence you provide.** It cannot discover the truth by itself. A score of 95 does not mean a 95% chance that a value is correct. Its purpose is to make data-quality decisions explicit, consistent, and inspectable.

Supported Python versions: `3.9` through `3.14`.

## Release Status

Latest release: [v0.8.0](https://github.com/h3pdesign/data-reliability-index/releases/tag/v0.8.0)

`v0.8.0` makes the SDK fail closed end to end:

- **Unknown is not a pass.** Every evidence check now defaults to unproven (`0.0`, unverified timestamp).
- **Values are sealed.** `ReliableData` no longer exposes `.value`; you get the value through a policy check with `data.resolve(policy, profile)`.
- **Stored scores are not trusted.** Gates re-derive the score and tier from the stored evidence under the scoring profile.
- **Datasets fail closed.** A declared `DatasetRequirement` stops the work when too little reliable data remains.

These are breaking changes; see the [changelog](https://github.com/h3pdesign/data-reliability-index/blob/main/CHANGELOG.md) for migration notes. Wheels and source distributions are published on PyPI with artifact provenance attestations by the release workflow.

## Features

- Pydantic models for reliability metadata and policies.
- Scanning engine for computing reliability scores from validation evidence.
- Tiered trust classification with scores from 0 to 100.
- Automatic trust-tier assignment from score and verification signals.
- Trace hash computation and verification support.
- HMAC-SHA256 signature verification for authenticated payload integrity.
- Policy-based acceptance checks for individual records.
- Structured accept/reject decisions for audits and ingestion logs.
- Sealed values that are released only through a verified policy check.
- Score and tier re-derivation from stored evidence, so forged or stale scores are rejected.
- Declared dataset requirements that fail closed when too little reliable data remains.
- Policy and requirement fingerprints for citing the exact thresholds used.
- Evidence templates for common source types.
- Driver-neutral database helpers for SQL, analytical, and document stores.
- Batch and streaming row scanning for small files and large datasets.
- Optional Pandas helpers for filtering DataFrames by reliability metadata.
- FastAPI example for rejecting low-reliability input at ingestion time.
- CLI for scanning JSON and JSONL records.
- MkDocs documentation for concepts and API usage.

## Installation

Install from PyPI:

```bash
pip install data-reliability-index
```

Optional integrations:

```bash
pip install "data-reliability-index[pandas]"
pip install "data-reliability-index[api]"
pip install "data-reliability-index[postgres]"
pip install "data-reliability-index[mysql]"
pip install "data-reliability-index[duckdb]"
pip install "data-reliability-index[mongo]"
pip install "data-reliability-index[polars]"
pip install "data-reliability-index[arrow]"
```

To pin the release version:

```bash
pip install data-reliability-index==0.8.0
```

For local development from this repository:

```bash
pip install -e ".[test]"
```

## Quick Start

This example assumes that independent checks have established the record's completeness, source, calibration history, schema, metadata, and timestamp. Those illustrative results are supplied explicitly. No signature or duplicate check is claimed. The reference and tolerance belong to the controlled test described above; choose real tolerances from your test procedure, including the relevant measurement uncertainty.

```python
from data_reliability import (
    DataTier, ReferenceValue, ReliabilityPolicy, ReliabilityScanner,
    ValidationEvidence,
)

scanner = ReliabilityScanner()
# Record the independent reference and predefined acceptance tolerance.
reference = ReferenceValue(
    field="temperature", value=21.5, tolerance=0.2,
    reference_id="lab-baseline-v1", unit="celsius",
    source="independent calibrated reference thermometer",
)
evidence = ValidationEvidence(
    completeness=1.0,
    consistency=1.0,           # Capped by the actual reference agreement below.
    provenance=1.0,
    cryptographic_verification=0.0,
    calibration=1.0,
    schema_compliance=1.0,
    anomaly_detection=1.0,     # Capped by the actual reference agreement below.
    duplicate_detection=0.0,
    metadata_quality=1.0,
    timestamp_verified=True,
    calibration_version="sensor-calibration-v1",
)

# Illustrative thresholds, not a universal scientific acceptance standard.
policy = ReliabilityPolicy(
    minimum_score=70,
    maximum_tier=DataTier.TIER_2,
    require_reference_checks=True,
)

for temperature, expected_acceptance in [(21.4, True), (28.0, False)]:
    data = scanner.scan(
        {"temperature": temperature, "unit": "celsius"},
        source_id="sensor-a",
        evidence=evidence,
        references=[reference],
        required_fields=["temperature", "unit"],
    )
    # Passing the profile re-derives the score from the stored evidence instead of trusting it.
    decision = policy.assess(data.reliability, scanner.profile)
    print(temperature, decision.accepted, decision.reasons)
    assert decision.accepted is expected_acceptance
```

The first reading is accepted under this example policy; the second is rejected. To use an accepted value, call `data.resolve(policy, scanner.profile)`, which returns `None` for a rejected record. `references=[reference]` evaluates each actual observation, and `require_reference_checks=True` requires a passing result. All temperatures must already use compatible units: the SDK does not convert units or verify a calibration certificate. See [Reference Comparisons](https://github.com/h3pdesign/data-reliability-index/blob/main/docs/reference-comparisons.md) for aggregation and audit details.

Failed required-field checks or explicitly requested hash/HMAC checks also reject independently of score and tier. Their outcomes are retained in the evidence snapshot and reported by `decision.validation_passed`. An omitted check is unknown, not a verified pass; legacy snapshots without these fields retain their previous policy behavior.

## Fail Closed at the Dataset Level

A study or training run needs enough accepted data, not just accepted records. Declare that requirement before looking at results; if it is not met, no records are returned:

```python
from data_reliability import DataTier, DatasetRequirement, ReliabilityPolicy, default_profile, require_reliable_dataset

requirement = DatasetRequirement(
    policy=ReliabilityPolicy(minimum_score=90, maximum_tier=DataTier.TIER_1),
    profile=default_profile(),  # every record's score is re-derived under this profile
    minimum_accepted=500,
    purpose="primary analysis",
)
print(requirement.fingerprint())  # cite with your results

# scanned_records: ReliableData objects from ReliabilityScanner.scan(...)
trusted = require_reliable_dataset(scanned_records, requirement)  # raises InsufficientReliableDataError
```

Use `assess_dataset()` to get the report without raising. On the command line, `dri scan --minimum-accepted 500 --report report.json --accepted-output accepted.jsonl` writes accepted records only when the requirement is met and exits with status `3` when it is not. See [Dataset Gates](https://github.com/h3pdesign/data-reliability-index/blob/main/docs/datasets.md).

## Sealed Values and Verified Scores

Every `ValidationEvidence` check defaults to unproven, so set only what your validators established. `ValidationEvidence.unverified(...)` does the same but also rejects misspelled field names.

A `ReliableData` record does not expose its value as an attribute. `data.resolve(policy, profile)` returns the value only if the record passes the policy after its score, tier, and evidence hash have been re-derived from the stored evidence snapshot under `profile`; otherwise it returns `None`. `data.unchecked_value()` bypasses all checks and is meant for audit logs, quarantine, and storage. Serialization still carries the value.

Re-derivation proves that the stored score follows from the stored evidence under the named profile. It cannot prove the evidence itself is true; that still depends on your validators.

## How the Data Reliability Index Works

The Data Reliability Index models the complete lifecycle of a data point as it moves from raw input into a trusted dataset. Rather than treating all data equally, the system evaluates, scores, and classifies every record before it becomes eligible for trusted use.

Raw data can enter from APIs, IoT devices, calibrated sensors, databases, files, and user submissions. Because these sources differ in quality and provenance, every incoming record starts as untrusted until it has been analyzed.

The scanning engine combines supplied validation evidence for completeness, consistency, provenance, cryptographic verification, calibration, schema compliance, anomaly detection, duplicate detection, and metadata quality. Reference helpers perform numeric comparisons; the scanner also supports required-field and integrity checks. Other evidence must come from your validators. Every evidence check defaults to unproven; template values are assumptions, not proof that checks ran.

Each scan produces:

- A numeric reliability score from `0` to `100`, summarizing evidence under the selected profile.
- A project-defined trust tier from `TIER_1` to `TIER_3`, based on that profile's thresholds.
- A trace hash that can be used to verify whether the data changed.
- The scoring profile name and version used for reproducibility.
- A `ReliableData` wrapper containing the original value and its reliability metadata.

Together, the numeric score and trust tier provide more information than either metric alone. The score enables precise filtering and ranking, while the tier gives an immediately understandable description of the data's verification level.

## Evidence Templates

Templates provide conservative starting points so users do not need to manually set every evidence value for common source types:

- `verified-sensor`
- `trusted-api`
- `cleaned-dataset`
- `user-submission`
- `historical-record`
- `climate-station`

Use templates as defaults and override only values you can justify:

```python
from data_reliability import evidence_from_template

evidence = evidence_from_template(
    "trusted-api",
    cryptographic_verification=1.0,
    notes=["Provider payload signature verified at ingestion."],
)
```

## Trust Tiers

The system classifies data into three profile-defined trust levels. These are not externally certified quality grades:

| Tier | Trust level | Typical sources | Intended use |
| --- | --- | --- | --- |
| `TIER_1` | Highest profile tier | Data meeting the profile's strongest evidence thresholds | Workflows with separately validated domain requirements |
| `TIER_2` | High trust | Cleaned secondary datasets, indirect measurements, partially validated or derived information | Analytics, forecasting, and most production workloads |
| `TIER_3` | Moderate trust | User-generated content, self-reported information, weakly verified external sources | Exploratory analysis and workflows requiring additional validation |

## Intelligent Decision Pipeline

Based on the analysis results, data follows one of two paths:

- Rejected data: records failing minimum reliability requirements are isolated and excluded from trusted datasets.
- Accepted data: records meeting validation thresholds can be stored in trusted repositories while remaining fully traceable.

Every accepted record retains its reliability score, trust tier, provenance metadata, validation evidence, cryptographic integrity information, and audit context. Trust is not only calculated once; it remains transparent and reproducible throughout the data lifecycle.

## Transparent Scoring

The scanner creates a numeric score by applying profile weights to the evidence dimensions. Each evidence value is normalized from `0.0` to `1.0`, multiplied by the active profile's weight, and converted to a `0` to `100` score. Missing timestamps apply an additional penalty when timestamp verification is required.

Trust tiers are then assigned by explicit profile criteria:

- `TIER_1`: the record must pass the Tier 1 minimum score and all required evidence thresholds.
- `TIER_2`: the record must pass the Tier 2 minimum score and all required evidence thresholds.
- `TIER_3`: fallback for records that do not satisfy Tier 1 or Tier 2.

The package includes three profiles:

| Profile | Purpose | Tier behavior |
| --- | --- | --- |
| `default_profile()` | General application, API, and analytics data | Tier 1 requires high score, provenance, cryptographic verification, schema compliance, and verified timestamp |
| `scientific_profile()` | Research data across scientific fields | Increases weight and thresholds for provenance, calibration, consistency, anomaly checks, and reproducibility signals |
| `climate_record_profile()` | Weather and climate record data | Emphasizes calibrated instruments, station metadata, consistency with comparison stations, anomaly checks, and provenance |

Scores are comparable only when the evidence definitions, weights, profile version, and validation methods are compatible. A profile name alone does not establish comparability.

Choose thresholds using representative reference data and assess false acceptance and false rejection on held-out records. A score of `95` does not mean a 95% probability that the observation is correct. The legacy `evidence_confidence` and `uncertainty` fields are the mean evidence value and its complement, not statistical confidence or measurement uncertainty. See [Scientific Use](https://github.com/h3pdesign/data-reliability-index/blob/main/docs/scientific-use.md) for interpretation and validation requirements.

You can inspect why a record received its tier:

```python
from data_reliability import ReliabilityScanner, ValidationEvidence, climate_record_profile

scanner = ReliabilityScanner(profile=climate_record_profile())
evidence = ValidationEvidence(
    completeness=0.98,
    consistency=0.96,
    provenance=0.96,
    calibration=0.96,
    schema_compliance=0.92,
    anomaly_detection=0.96,
    metadata_quality=0.60,
)

print(scanner.tier_evaluation(evidence))
```

For climate records, this makes methodological uncertainty visible. A temperature record with strong provenance and calibration can still fail Tier 1 if station metadata, anomaly checks, timestamp verification, or comparison-station consistency are insufficient.

## Authenticated Payloads

For trusted ingestion paths, the SDK can verify an upstream HMAC-SHA256 signature before raising cryptographic evidence:

```python
from data_reliability import ReliabilityScanner, compute_hmac_signature

value = {"temperature": 21.4, "unit": "celsius"}
signature = compute_hmac_signature(value, "sensor-a", "shared-secret")

reliable = ReliabilityScanner().scan(
    value,
    source_id="sensor-a",
    expected_signature=signature,
    signing_secret="shared-secret",
)
```

Use HMAC secrets only for authenticated systems you control. For public third-party signatures, use the provider's signature scheme before passing the result into DRI evidence.

For payload integrity checks, see [Integrity Checks](https://github.com/h3pdesign/data-reliability-index/blob/main/docs/integrity-checks.md).
For value-quality checks against predefined ground truth or reference values, see [Reference Comparisons](https://github.com/h3pdesign/data-reliability-index/blob/main/docs/reference-comparisons.md).
For research workflows, see [Scientific Use](https://github.com/h3pdesign/data-reliability-index/blob/main/docs/scientific-use.md).

## Ground Truth and Reference Checks

For scientific or quality-controlled workflows, define reference values before the data is scored. The index can then show how well observed values match the predefined ground truth, tolerance, source, and method.

```python
from data_reliability import (
    ReferenceValue,
    ReliabilityScanner,
    ValidationEvidence,
    compare_to_references,
    evidence_from_reference_comparison,
    scientific_profile,
)

record = {"temperature": 21.4, "humidity": 48.0, "unit": "metric"}

comparison = compare_to_references(
    record,
    [
        ReferenceValue(
            field="temperature",
            value=21.5,
            tolerance=0.2,
            reference_id="lab-temp-gt",
            source="validated lab baseline",
            unit="celsius",
        ),
        ReferenceValue(
            field="humidity",
            value=50.0,
            tolerance=3.0,
            reference_id="lab-humidity-gt",
            source="validated lab baseline",
            unit="percent",
        ),
    ],
)

evidence = evidence_from_reference_comparison(
    comparison,
    base=ValidationEvidence(
        provenance=1.0,
        calibration=1.0,
        schema_compliance=1.0,
        metadata_quality=1.0,
    ),
)

reliable = ReliabilityScanner(profile=scientific_profile()).scan(
    record,
    source_id="lab-sensor-a",
    evidence=evidence,
)

print(comparison.passed)
print(comparison.quality_score)
print(reliable.reliability.score)
```

This is different from hash verification. Hashes show whether a payload changed. Reference checks show whether values are close enough to predefined quality targets.

## Database Usage

The SDK does not require a database driver. It emits plain dictionaries so the same reliability metadata can be stored in small local databases such as SQLite and DuckDB, production SQL databases such as PostgreSQL and MySQL, analytical warehouses, or document stores.

```python
from data_reliability import ValidationEvidence, scan_row

row = {"temperature": 21.4, "unit": "celsius"}
scored_row = scan_row(
    row,
    source_id="sensor-a",
    evidence=ValidationEvidence(
        completeness=1.0, consistency=1.0, provenance=1.0, cryptographic_verification=1.0,
        calibration=1.0, schema_compliance=1.0, anomaly_detection=1.0, duplicate_detection=1.0,
        metadata_quality=1.0, timestamp_verified=True,
    ),
    required_fields=["temperature", "unit"],
)

assert scored_row["dri_score"] >= 90
assert scored_row["dri_tier"] == 1
```

For large datasets, stream rows instead of materializing everything:

```python
from data_reliability import iter_scan_rows

# Pass the evidence your validators established for this batch; without it every row scores 0.
for scored_row in iter_scan_rows(rows, source_id_field="id", evidence=batch_evidence, required_fields=["temperature", "unit"]):
    write_to_database(scored_row)
```

Generate reliability column definitions for common SQL engines:

```python
from data_reliability import reliability_columns_ddl

print(reliability_columns_ddl(dialect="postgres"))
```

For SQL tables, store the generated `dri_*` columns beside the source data. For document databases, store `metadata_to_document(reliable.reliability)` as a nested reliability object.

For rejected records, store `decision_to_document(policy.assess(reliable.reliability, scanner.profile))` in quarantine or ingestion logs so policy reasons remain auditable.

## CLI Usage

```bash
dri scan records.jsonl --jsonl --source-id-field id --required-field temperature --required-field unit
```

The CLI emits one JSON result per scanned record with the original value, reliability metadata, and policy decision. Without `--evidence`, every record scores 0 and is rejected; add `--fail-on-rejection` to make that a non-zero exit, or `--minimum-accepted` to gate the whole dataset.

## SDK and Security Notes

This project is intended to be used as an SDK. The core package keeps dependencies small, exposes typed Pydantic models, avoids dynamic code execution, and uses deterministic SHA-256 trace hashes to detect changed payloads. Hashes are integrity signals, not proof of source identity by themselves; use authenticated ingestion, HMAC or provider signature verification, database permissions, and private vulnerability reporting for production systems.

## Pandas Filtering

```python
import pandas as pd
from data_reliability import DataTier, ReliabilityMetadata, ReliabilityPolicy, filter_reliable_df

df = pd.DataFrame([
    {
        "value": 10,
        "reliability": ReliabilityMetadata(
            score=95,
            tier=DataTier.TIER_1,
            source_id="sensor-a",
            trace_hash="abc123",
            timestamp_verified=True,
        ),
    },
])

policy = ReliabilityPolicy(minimum_score=90, maximum_tier=DataTier.TIER_2)
trusted = filter_reliable_df(df, policy)
```

This filter applies the policy to stored metadata. For metadata you did not produce yourself, verify it first with `policy.assess(meta, profile)` or `verify_metadata(meta, profile)`.

## Documentation

The [project website](https://h3pdesign.github.io/data-reliability-index/) shows sample cases with real SDK output in English, German, Danish, French, Spanish, Japanese, and Simplified Chinese, and hosts the [rendered documentation](https://h3pdesign.github.io/data-reliability-index/docs/). The site is built from [`pages/`](https://github.com/h3pdesign/data-reliability-index/blob/main/pages/) by the Pages workflow; preview it locally with `python pages/build.py _site && mkdocs build --site-dir _site/docs`.

The project documentation lives in [`docs/`](https://github.com/h3pdesign/data-reliability-index/blob/main/docs/) and can be served locally with MkDocs:

```bash
pip install -e ".[docs]"
mkdocs serve
```

Start with:

- [Goal and principles](https://github.com/h3pdesign/data-reliability-index/blob/main/docs/goal.md)
- [Concepts](https://github.com/h3pdesign/data-reliability-index/blob/main/docs/concepts.md)
- [Dataset gates](https://github.com/h3pdesign/data-reliability-index/blob/main/docs/datasets.md)
- [Integrity checks](https://github.com/h3pdesign/data-reliability-index/blob/main/docs/integrity-checks.md)
- [Scientific use](https://github.com/h3pdesign/data-reliability-index/blob/main/docs/scientific-use.md)
- [Reference comparisons](https://github.com/h3pdesign/data-reliability-index/blob/main/docs/reference-comparisons.md)
- [Core models](https://github.com/h3pdesign/data-reliability-index/blob/main/docs/api/core.md)
- [Scanning engine](https://github.com/h3pdesign/data-reliability-index/blob/main/docs/api/scanner.md)
- [Evidence templates](https://github.com/h3pdesign/data-reliability-index/blob/main/docs/api/templates.md)
- [Database helpers](https://github.com/h3pdesign/data-reliability-index/blob/main/docs/api/database.md)
- [Pandas extension](https://github.com/h3pdesign/data-reliability-index/blob/main/docs/api/pandas.md)
- [FastAPI example](https://github.com/h3pdesign/data-reliability-index/blob/main/docs/api/fastapi.md)
- [Release and publishing](https://github.com/h3pdesign/data-reliability-index/blob/main/docs/release.md)

The longer project rationale is available in [`data-reliability.md`](https://github.com/h3pdesign/data-reliability-index/blob/main/data-reliability.md).

## Development

Run the test suite:

```bash
pip install -e ".[test]"
pytest
```

Build package artifacts:

```bash
pip install -e ".[build]"
python -m build
python -m twine check dist/*
```

Run the FastAPI example:

```bash
pip install -e ".[api]"
uvicorn examples.fastapi_app:app --reload
```

## Support

Data Reliability Index is developed independently. If it helps your work, you can support it through [GitHub Sponsors](https://github.com/sponsors/h3pdesign), [Patreon](https://www.patreon.com/h3p), [Buy Me a Coffee](https://buymeacoffee.com/h3pdesign), or [PayPal](https://paypal.me/h3pdesign). Every contribution is optional, and every feature stays free and open source.

## Contributing

Contributions are welcome. See [CONTRIBUTING.md](https://github.com/h3pdesign/data-reliability-index/blob/main/CONTRIBUTING.md) for the local workflow and pull request expectations.

## Security

Please report security issues privately. See [SECURITY.md](https://github.com/h3pdesign/data-reliability-index/blob/main/SECURITY.md).

## License

Licensed under the [Apache License 2.0](https://github.com/h3pdesign/data-reliability-index/blob/main/LICENSE).
