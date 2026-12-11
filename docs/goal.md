# Goal and Principles

## The goal in one sentence

**A value should not reach a decision, an analysis, or a model unless it carries the evidence for why it can be trusted, that evidence is checked against thresholds declared in advance, and the work stops if too little data passes.**

The Data Reliability Index (DRI) treats reliability as a property of each data point, stored next to the value, instead of something an analyst infers later. The [project rationale](https://github.com/h3pdesign/data-reliability-index/blob/main/data-reliability.md) argues that silently accepting every recorded value contributes to irreproducible research and fragile machine-learning systems. Its closing rule is: *no claim without traceable reliability; no dataset without declared thresholds.*

## Principles

1. **Evidence travels with the value.** Every scanned record carries a score, a tier, the profile and version that produced them, an evidence snapshot, and hashes that make later changes detectable.
2. **Unknown is not a pass.** A check that was not performed must not count as passed. Every evidence check defaults to `0.0` and an unverified timestamp, and hand-built metadata defaults to the same.
3. **Values are sealed.** A `ReliableData` record releases its value only through `data.resolve(policy, profile)`. The only way around the check is the explicitly named `unchecked_value()`, meant for audit and storage.
4. **Stored scores are not trusted.** Gates re-derive the score, tier, and evidence hash from the stored evidence under the scoring profile, so a forged or stale score is rejected.
5. **Hard failures cannot be averaged away.** Failed reference, required-field, and integrity checks reject a record regardless of its aggregate score.
6. **Thresholds are declared, not tuned afterwards.** A `ReliabilityPolicy` states per-record thresholds; a `DatasetRequirement` adds the scoring profile and how much accepted data the intended use needs. Both have fingerprints that can be cited with results.
7. **Fail closed.** If too little data passes the declared requirement, `require_reliable_dataset()` returns nothing and raises, and `dri scan --minimum-accepted` exits with status `3` and removes its accepted-records file.
8. **Decisions are traceable.** Every accept or reject carries reasons, and every dataset gate produces a report, including a hash identifying the accepted records by value, source, and evidence.

## What DRI is not

- **Not a truth oracle.** It assesses data against the references, rules, and evidence you supply. A score of 95 is not a 95% probability of correctness.
- **Not a certification.** Tiers are defined by a scoring profile, not by an external standards body.
- **Not a substitute for domain methodology.** Measurement uncertainty, calibration programs, and study design remain your responsibility; see [Scientific Use](scientific-use.md).

## Where the SDK still falls short of the goal

These gaps remain. They are candidates for future versions.

- **Evidence is only as true as its validators.** Re-deriving a score proves it follows from the stored evidence under the named profile. It cannot prove the evidence itself, so someone who controls both evidence and score can still submit a consistent record. Sign or authenticate evidence at the source when that matters.
- **Sealing is a Python convention.** `unchecked_value()` and private attributes can still be reached deliberately; the boundary prevents accidents, not determined misuse.
- **Per-record checks verify only when asked.** `assess`, `allows`, `filter`, `trusted_records`, and `filter_reliable_df` without a profile take the stored score as given (decisions report `evidence_passed=None`). Dataset gates and `resolve` always verify.
- **Trace hashes need JSON-native values.** Values containing `datetime`, `bytes`, `set`, or non-finite numbers are hashed through their string form and fail verification after a JSON round trip.
- **Policies are mutable.** A `DatasetRequirement` copies its policy and profile and refuses to run if either copy changes, but a standalone policy is not protected.
- **Tiers are profile-defined.** The rationale gives tiers fixed meanings (Tier 1 means cryptographically verified, calibrated, direct measurement). In the SDK a tier means whatever the active profile's criteria say, so tiers from different profiles are not comparable.
- **Python only.** The rationale calls for canonical schemas, Swift and TypeScript SDKs, and API middleware. Only the Python SDK and a FastAPI example exist today.
