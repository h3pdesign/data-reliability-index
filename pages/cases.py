"""Run the demo cases against the installed SDK and return their real results.

Every number shown on the demo site comes from this module, so the site cannot
drift from what the package actually does.
"""
from __future__ import annotations

from importlib.metadata import version
from typing import Any

from data_reliability import (
    DataTier,
    DatasetRequirement,
    InsufficientReliableDataError,
    ReferenceValue,
    ReliabilityPolicy,
    ReliabilityScanner,
    ReliableData,
    ValidationEvidence,
    assess_dataset,
    compute_hmac_signature,
    default_profile,
    evidence_from_template,
    require_reliable_dataset,
)

PROFILE = default_profile()
SCANNER = ReliabilityScanner(profile=PROFILE)
BASE_POLICY = ReliabilityPolicy(minimum_score=70, maximum_tier=DataTier.TIER_2)
POLICY = BASE_POLICY.model_copy(update={"require_reference_checks": True})


def _row(label: str, value: Any, item: ReliableData, policy: ReliabilityPolicy = POLICY) -> dict[str, Any]:
    decision = policy.assess(item.reliability, PROFILE)
    return {
        "label": label,
        "value": value,
        "score": item.reliability.score,
        "tier": int(item.reliability.tier),
        "accepted": decision.accepted,
        "reasons": list(decision.reasons),
    }


def sensor_reference_case() -> dict[str, Any]:
    reference = ReferenceValue(field="temperature", value=21.5, tolerance=0.2, reference_id="lab-v1", unit="celsius")
    evidence = evidence_from_template("verified-sensor", timestamp_verified=True)
    rows = []
    for source_id, reading in (("sensor-a", 21.4), ("sensor-b", 28.0), ("sensor-c", None)):
        record = {"id": source_id, "temperature": reading, "unit": "celsius"}
        item = SCANNER.scan(record, source_id, evidence, required_fields=["temperature"], references=[reference])
        rows.append(_row(source_id, reading, item))
    return {"id": "reference", "rows": rows}


def same_value_case() -> dict[str, Any]:
    value = {"temperature": 21.4, "unit": "celsius"}
    sources = (
        ("verified-sensor", evidence_from_template("verified-sensor", timestamp_verified=True)),
        ("user-submission", evidence_from_template("user-submission")),
        ("no-evidence", ValidationEvidence.unverified()),
    )
    rows = [_row(label, 21.4, SCANNER.scan(value, f"demo-{label}", evidence), BASE_POLICY) for label, evidence in sources]
    return {"id": "same-value", "rows": rows}


def signature_case() -> dict[str, Any]:
    secret = "demo-shared-secret"
    value = {"meter": "m-17", "kwh": 412.6}
    good = compute_hmac_signature(value, "meter-17", secret)
    evidence = evidence_from_template("trusted-api", timestamp_verified=True)
    rows = []
    for label, sent in (("signed", value), ("altered-in-transit", {**value, "kwh": 214.6})):
        item = SCANNER.scan(sent, "meter-17", evidence, expected_signature=good, signing_secret=secret)
        rows.append(_row(label, sent["kwh"], item, BASE_POLICY))
    return {"id": "signature", "rows": rows}


def tamper_case() -> dict[str, Any]:
    evidence = evidence_from_template("verified-sensor", timestamp_verified=True)
    stored = SCANNER.scan({"temperature": 21.4}, "sensor-a", evidence)
    document = stored.model_dump(mode="json")
    document["value"] = {"temperature": 24.1}  # edited in the database after scoring
    edited = ReliableData.model_validate(document)
    requirement = DatasetRequirement(policy=BASE_POLICY, profile=PROFILE, minimum_accepted=1)
    rows = []
    for label, item in (("as-scored", stored), ("edited-later", edited)):
        rejected = assess_dataset([item], requirement).rejected
        rows.append({
            "label": label, "value": item.unchecked_value()["temperature"],
            "score": item.reliability.score, "tier": int(item.reliability.tier), "accepted": not rejected,
            "reasons": [f"failed gate: {gate}" for gate in rejected[0].failed_gates] if rejected else [],
        })
    return {"id": "tamper", "rows": rows}


def dataset_gate_case() -> dict[str, Any]:
    good = evidence_from_template("verified-sensor", timestamp_verified=True)
    weak = evidence_from_template("user-submission")
    records = [SCANNER.scan({"reading": i}, f"station-{i}", good if i < 7 else weak) for i in range(10)]
    requirement = DatasetRequirement(
        policy=BASE_POLICY, profile=PROFILE, minimum_accepted=8, purpose="demo: declared before looking at the data",
    )
    try:
        require_reliable_dataset(records, requirement)
    except InsufficientReliableDataError as error:
        report = error.report
    else:  # pragma: no cover - the demo is built to fail closed
        raise AssertionError("dataset gate should fail closed")
    return {
        "id": "dataset-gate",
        "report": {
            "total": report.total, "accepted": report.accepted, "rejected": report.rejected,
            "minimum_accepted": requirement.minimum_accepted, "sufficient": report.sufficient,
            "reasons": list(report.reasons), "requirement_fingerprint": report.requirement_fingerprint[:16],
        },
    }


def run_cases() -> dict[str, Any]:
    return {
        "sdk_version": version("data-reliability-index"),
        "profile": f"{PROFILE.name} v{PROFILE.version}",
        "cases": [sensor_reference_case(), same_value_case(), signature_case(), tamper_case(), dataset_gate_case()],
    }


if __name__ == "__main__":
    import json

    print(json.dumps(run_cases(), indent=2))
