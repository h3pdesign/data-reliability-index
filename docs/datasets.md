# Dataset Gates

Per-record policies decide whether one value may be used. A study, report, or training run also needs enough accepted data. Lowering thresholds after seeing results in order to reach a sample size undermines the whole approach, so DRI lets you declare the dataset requirement up front and fail closed when it is not met.

## Declare a requirement

```python
from data_reliability import DataTier, DatasetRequirement, ReliabilityPolicy, scientific_profile

requirement = DatasetRequirement(
    policy=ReliabilityPolicy(minimum_score=90, maximum_tier=DataTier.TIER_1),
    profile=scientific_profile(),  # scores are re-derived under this profile
    minimum_accepted=500,
    minimum_acceptance_rate=0.6,   # optional
    purpose="primary analysis, pre-registered 2026-12-01",
)
print(requirement.fingerprint())   # cite this with your results
```

`minimum_accepted` is required and must be at least `1`, so a requirement always states how much reliable data the use needs. Choose it from your analysis plan (for example a power calculation), not from how much data happens to pass.

A score threshold only means something under a specific scoring profile, so the profile is required. Every record's score, tier, timestamp flag, and evidence hash are re-derived from its stored evidence snapshot under that profile; a record scored with another profile, or whose stored score does not follow from its evidence, is rejected. The full profile (weights and tier criteria) is part of the requirement fingerprint.

The requirement keeps its own copies of the policy and profile. If either copy is changed after the requirement is created, every gate function raises `ValueError` instead of running with altered thresholds.

## Fail closed

```python
import json
from pathlib import Path
from data_reliability import InsufficientReliableDataError, report_to_document, require_reliable_dataset

# scanned_records: ReliableData objects from ReliabilityScanner(profile=scientific_profile()).scan(...)
try:
    trusted = require_reliable_dataset(scanned_records, requirement)
except InsufficientReliableDataError as error:
    Path("dataset-report.json").write_text(json.dumps(report_to_document(error.report)))
    raise
```

`require_reliable_dataset` returns only accepted records, or raises with a `DatasetReport`. It never returns a partial result. The returned records are still sealed; read each value with `record.resolve(requirement.policy, requirement.profile)`.

## What counts as accepted

Each record is assessed again under the declared policy; earlier decisions are not trusted. A record is rejected if it fails any of these gates:

| Gate | Fails when |
| --- | --- |
| `score`, `tier`, `timestamp`, `reference`, `validation` | The corresponding `ReliabilityPolicy` check fails. |
| `evidence` | The record was scored by a different profile or version, has no valid evidence snapshot, or its stored score, tier, timestamp flag, or evidence hash does not match what the evidence produces under the profile. |
| `trace_hash` | The value no longer matches its stored trace hash (`assess_dataset` and `require_reliable_dataset` only; disable with `verify_trace_hash=False`). Values must be JSON-native (no `datetime`, `set`, `bytes`, or `NaN`) to verify after a storage round trip. |

## Inspect without raising

`assess_dataset(records, requirement)` returns the accepted records, the rejected records with the gates each failed (for quarantine), and the report. Use `report.sufficient` to decide what happens next.

For large streams, use `summarize_metadata(metadata_iterable, requirement)`, which counts in one pass without keeping records, or feed records one at a time to a `DatasetTally`. These work from metadata only, so they re-derive scores but cannot verify trace hashes.

## The report

| Field | Meaning |
| --- | --- |
| `requirement`, `requirement_fingerprint`, `policy_fingerprint` | Exactly which requirement and thresholds were applied. |
| `total`, `accepted`, `rejected`, `acceptance_rate` | Counts for the dataset. The rate is not rounded. |
| `accepted_by_tier`, `mean_accepted_score` | Composition of what passed. |
| `failed_gates` | Rejected records per gate. A record can fail several. |
| `accepted_set_hash` | SHA-256 over the sorted trace hash and evidence hash pairs of accepted records, so a result can be traced to the values, sources, and evidence it used. |
| `fingerprint_version` | Format version of the fingerprints in the report. |
| `sufficient`, `reasons` | Whether the declared requirement was met, and why not. |

Store `report_to_document(report)` with the analysis outputs. An empty dataset is always insufficient.

## Command line

```bash
dri scan records.jsonl --jsonl --profile scientific --minimum-score 90 --maximum-tier 1 \
  --minimum-accepted 500 --minimum-acceptance-rate 0.6 \
  --report dataset-report.json --accepted-output accepted.jsonl
```

- Standard output still streams one audit line per record, accepted or not. It is not gated; do not feed it to a loader.
- `--accepted-output` is the gated output. It receives the same JSON lines as standard output (value, reliability, decision), but only for accepted records, written to a temporary file that replaces the target only if the requirement is met. Existing `--accepted-output` and `--report` files are removed when a run starts, so a failed or crashed run never leaves an earlier run's results where a loader could pick them up. A symlinked target is replaced, not followed.
- The report goes to `--report` (written atomically after the accepted file), or to standard error if omitted. The requirement uses the scanner's profile.
- Exit status `3` means the requirement was not met and takes precedence over status `1` from `--fail-on-rejection`. With `--fail-on-rejection`, a sufficient dataset that still had some rejections writes its accepted file and exits `1`.
- Invalid dataset options exit with status `2`, including output paths that equal the input or each other, or whose directory is missing or not writable.

## Fingerprints

Fingerprints are SHA-256 hashes of a versioned, canonical JSON form of the object. A policy fingerprint covers its thresholds. A requirement fingerprint covers every field, including `purpose`, so editing the purpose text changes it. If a future release adds fields or changes the format, it will bump the fingerprint format version and say so in the changelog.

Fingerprints identify thresholds; they do not prove when they were chosen. To show a requirement was fixed before the data was seen, publish or timestamp the fingerprint in advance, for example in a pre-registration.
