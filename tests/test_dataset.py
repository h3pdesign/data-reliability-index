import json

import pytest

from data_reliability import (
    DataTier,
    DatasetRequirement,
    InsufficientReliableDataError,
    ReliabilityMetadata,
    ReliabilityPolicy,
    ReliabilityScanner,
    ReliableData,
    default_profile,
    scientific_profile,
    ValidationEvidence,
    assess_dataset,
    report_to_document,
    require_reliable_dataset,
    summarize_metadata,
)
from data_reliability.cli import main
from tests.evidence_helpers import checked_evidence

STRONG = checked_evidence(cryptographic_verification=1.0, calibration=1.0)
CLI_EVIDENCE = json.dumps(STRONG.model_dump(mode="json"))
POLICY = ReliabilityPolicy(minimum_score=90, maximum_tier=DataTier.TIER_1)
PROFILE = default_profile()
GOLDEN_POLICY_FINGERPRINT = "dbb5e387d3ed24e2be07f92ec2fdcf245007a91c3fc81b2959eaf52def52dd20"


def _records(strong: int, weak: int):
    scanner = ReliabilityScanner()
    return [
        scanner.scan({"i": i}, source_id=f"s{i}", evidence=STRONG) for i in range(strong)
    ] + [scanner.scan({"i": i}, source_id=f"w{i}") for i in range(weak)]


def test_unverified_evidence_starts_at_zero():
    evidence = ValidationEvidence.unverified(provenance=1.0)
    assert evidence.provenance == 1.0
    assert evidence.completeness == 0.0
    assert evidence.timestamp_verified is False
    assert ReliabilityScanner().score(ValidationEvidence.unverified()) == 0
    with pytest.raises(ValueError):
        ValidationEvidence.unverified(provenance=2.0)


def test_policy_fingerprint_is_stable_and_sensitive():
    same = ReliabilityPolicy(minimum_score=90, maximum_tier=DataTier.TIER_1)
    assert POLICY.fingerprint() == same.fingerprint()
    assert len(POLICY.fingerprint()) == 64
    assert POLICY.fingerprint() != ReliabilityPolicy(minimum_score=89, maximum_tier=DataTier.TIER_1).fingerprint()


def test_requirement_must_declare_minimum():
    with pytest.raises(ValueError):
        DatasetRequirement(policy=POLICY, profile=PROFILE, minimum_accepted=0)
    with pytest.raises(ValueError):
        DatasetRequirement(policy=POLICY, profile=PROFILE, minimum_accepted=1, minimum_acceptance_rate=1.5)
    requirement = DatasetRequirement(policy=POLICY, profile=PROFILE, minimum_accepted=1)
    assert requirement.fingerprint() != DatasetRequirement(policy=POLICY, profile=PROFILE, minimum_accepted=2).fingerprint()


def test_assess_dataset_reports_without_raising():
    requirement = DatasetRequirement(policy=POLICY, profile=PROFILE, minimum_accepted=2, minimum_acceptance_rate=0.5)
    assessment = assess_dataset(_records(strong=3, weak=1), requirement)
    report = assessment.report
    assert report.sufficient is True
    assert (report.total, report.accepted, report.rejected) == (4, 3, 1)
    assert report.acceptance_rate == 0.75
    assert report.accepted_by_tier == {"TIER_1": 3, "TIER_2": 0, "TIER_3": 0}
    assert report.failed_gates["score"] == 1
    assert report.policy_fingerprint == POLICY.fingerprint()
    assert report.requirement_fingerprint == requirement.fingerprint()
    assert len(assessment.accepted) == 3 and len(assessment.rejected) == 1
    assert assessment.rejected[0].failed_gates == ["score", "tier", "timestamp"]


def test_require_reliable_dataset_fails_closed():
    requirement = DatasetRequirement(policy=POLICY, profile=PROFILE, minimum_accepted=3)
    with pytest.raises(InsufficientReliableDataError) as excinfo:
        require_reliable_dataset(_records(strong=2, weak=10), requirement)
    report = excinfo.value.report
    assert report.sufficient is False
    assert report.accepted == 2
    assert "below required minimum 3" in str(excinfo.value)

    accepted = require_reliable_dataset(_records(strong=3, weak=10), requirement)
    assert len(accepted) == 3
    assert all(POLICY.allows(item.reliability) for item in accepted)


def test_acceptance_rate_gate_and_empty_dataset():
    requirement = DatasetRequirement(policy=POLICY, profile=PROFILE, minimum_accepted=1, minimum_acceptance_rate=0.5)
    report = assess_dataset(_records(strong=1, weak=3), requirement).report
    assert report.sufficient is False
    assert any("acceptance rate" in reason for reason in report.reasons)

    empty = assess_dataset([], requirement).report
    assert empty.sufficient is False
    assert empty.total == 0 and empty.acceptance_rate == 0.0 and empty.mean_accepted_score is None


def test_summarize_reassesses_metadata_and_never_trusts_prior_decisions():
    requirement = DatasetRequirement(policy=POLICY, profile=PROFILE, minimum_accepted=1)
    weak = _records(strong=0, weak=1)[0]
    doctored = POLICY.assess(weak.reliability).model_copy(update={"accepted": True})
    report = summarize_metadata([doctored.metadata], requirement)
    assert report.sufficient is False and report.accepted == 0


def test_requirement_detects_policy_changes_after_declaration():
    policy = ReliabilityPolicy(minimum_score=90, maximum_tier=DataTier.TIER_1)
    requirement = DatasetRequirement(policy=policy, profile=PROFILE, minimum_accepted=1)
    policy.minimum_score = 0  # caller's object is detached
    assert requirement.policy.minimum_score == 90
    requirement.policy.minimum_score = 0
    with pytest.raises(ValueError, match="modified"):
        assess_dataset(_records(strong=1, weak=0), requirement)
    other = DatasetRequirement(policy=POLICY, profile=PROFILE, minimum_accepted=1)
    other.profile.tier_1.minimum_score = 0
    with pytest.raises(ValueError, match="modified"):
        assess_dataset([], other)


def test_profile_evidence_and_trace_hash_gates():
    requirement = DatasetRequirement(policy=POLICY, profile=scientific_profile(), minimum_accepted=1)
    assessment = assess_dataset(_records(strong=2, weak=0), requirement)
    assert assessment.report.accepted == 0 and assessment.report.failed_gates["evidence"] == 2

    record = _records(strong=1, weak=0)[0]
    tampered = ReliableData(value={"i": 999}, reliability=record.reliability)
    requirement = DatasetRequirement(policy=POLICY, profile=PROFILE, minimum_accepted=1)
    assessment = assess_dataset([tampered], requirement)
    assert assessment.rejected[0].failed_gates == ["trace_hash"]
    assert assess_dataset([tampered], requirement, verify_trace_hash=False).report.accepted == 1


def test_forged_scores_are_rejected():
    weak = _records(strong=0, weak=1)[0]
    requirement = DatasetRequirement(policy=POLICY, profile=PROFILE, minimum_accepted=1)
    forged = ReliableData(
        value=weak.unchecked_value(),
        reliability=weak.reliability.model_copy(update={"score": 100, "tier": DataTier.TIER_1, "timestamp_verified": True}),
    )
    assert POLICY.allows(forged.reliability)  # without a profile the stored score is taken as given
    assert not POLICY.allows(forged.reliability, PROFILE)
    report = assess_dataset([forged], requirement).report
    assert report.accepted == 0 and report.failed_gates["evidence"] == 1

    hand_built = ReliabilityMetadata(score=100, tier=DataTier.TIER_1, source_id="x", trace_hash="x", timestamp_verified=True)
    decision = POLICY.assess(hand_built, PROFILE)
    assert decision.evidence_passed is False
    assert any("snapshot is missing" in reason for reason in decision.reasons)


def test_strict_defaults_and_sealed_value():
    assert ValidationEvidence() == ValidationEvidence.unverified()
    meta = ReliabilityMetadata(score=50, tier=DataTier.TIER_2, source_id="s", trace_hash="t")
    assert meta.timestamp_verified is False and meta.evidence_confidence == 0.0
    record = _records(strong=1, weak=0)[0]
    assert not hasattr(record, "value")
    restored = ReliableData.model_validate_json(record.model_dump_json())
    assert restored.unchecked_value() == record.unchecked_value() == {"i": 0}
    assert restored == record
    assert record.resolve(POLICY, PROFILE) == {"i": 0}
    assert _records(strong=0, weak=1)[0].resolve(POLICY, PROFILE) is None
    swapped = ReliableData.model_validate({**record.model_dump(mode="json"), "value": {"i": 999}})
    assert swapped.resolve(POLICY, PROFILE) is None
    with pytest.raises(TypeError):
        POLICY.resolve(record, None)
    with pytest.raises(ValueError):
        ReliableData.model_validate({"reliability": record.reliability.model_dump()})


def test_custom_weights_get_their_own_verifiable_profile():
    from data_reliability import ReliabilityWeights, verify_metadata

    scanner = ReliabilityScanner(weights=ReliabilityWeights(provenance=1.0))
    assert scanner.profile.version.startswith("1+weights-")
    record = scanner.scan({"i": 1}, "s", STRONG)
    assert verify_metadata(record.reliability, scanner.profile) == []
    assert verify_metadata(record.reliability, PROFILE) != []
    assert ReliabilityScanner(weights=PROFILE.weights).profile == PROFILE


def test_empty_dataset_insufficient_even_if_minimum_bypassed():
    requirement = DatasetRequirement(policy=POLICY, profile=PROFILE, minimum_accepted=1)
    bypassed = requirement.model_copy(update={"minimum_accepted": 0})
    assert assess_dataset([], bypassed).report.sufficient is False


def test_generator_input_and_rate_at_threshold():
    requirement = DatasetRequirement(policy=POLICY, profile=PROFILE, minimum_accepted=1, minimum_acceptance_rate=2 / 3)
    report = assess_dataset(iter(_records(strong=2, weak=1)), requirement).report
    assert report.acceptance_rate == 2 / 3 and report.sufficient is True
    assert report.accepted_set_hash is not None and len(report.accepted_set_hash) == 64


def test_fingerprint_golden_value():
    assert POLICY.fingerprint() == GOLDEN_POLICY_FINGERPRINT


def test_unverified_rejects_unknown_fields():
    with pytest.raises(ValueError, match="completness"):
        ValidationEvidence.unverified(completness=1.0)


def test_report_document_is_json_serializable():
    requirement = DatasetRequirement(policy=POLICY, profile=PROFILE, minimum_accepted=1, purpose="unit test")
    document = report_to_document(assess_dataset(_records(strong=1, weak=1), requirement).report)
    assert json.loads(json.dumps(document))["requirement"]["policy"]["maximum_tier"] == 1


def test_cli_dataset_gate(tmp_path, capsys):
    records = tmp_path / "records.jsonl"
    records.write_text('{"id":"a"}\n{"id":"b"}\n', encoding="utf-8")
    report_path = tmp_path / "report.json"
    accepted_path = tmp_path / "accepted.jsonl"
    base = ["scan", str(records), "--jsonl", "--source-id-field", "id", "--evidence", CLI_EVIDENCE]

    assert main([*base, "--minimum-accepted", "2", "--report", str(report_path), "--accepted-output", str(accepted_path)]) == 0
    report = json.loads(report_path.read_text(encoding="utf-8"))
    assert report["sufficient"] is True and report["accepted"] == 2
    assert report["requirement"]["profile"]["name"] == "default"
    assert len(capsys.readouterr().out.splitlines()) == 2
    assert len(accepted_path.read_text(encoding="utf-8").splitlines()) == 2

    # A failed run must not leave the previous run's accepted records behind.
    assert main([*base, "--minimum-accepted", "3", "--accepted-output", str(accepted_path), "--fail-on-rejection"]) == 3
    captured = capsys.readouterr()
    assert len(captured.out.splitlines()) == 2
    assert json.loads(captured.err)["sufficient"] is False
    assert not accepted_path.exists()
    assert [p.name for p in tmp_path.iterdir() if p.name.startswith(".dri-")] == []


@pytest.mark.parametrize("extra", [
    ["--minimum-acceptance-rate", "0.5"],
    ["--report", "out.json"],
    ["--report", ""],
    ["--accepted-output", "out.jsonl"],
    ["--minimum-accepted", "0"],
    ["--minimum-accepted", "1", "--minimum-acceptance-rate", "1.5"],
    ["--minimum-accepted", "1", "--minimum-acceptance-rate", "nan"],
])
def test_cli_rejects_invalid_dataset_options(tmp_path, extra):
    records = tmp_path / "records.jsonl"
    records.write_text('{"id":"a"}\n', encoding="utf-8")
    with pytest.raises(SystemExit) as excinfo:
        main(["scan", str(records), "--jsonl", *extra])
    assert excinfo.value.code == 2


def test_cli_output_paths_are_validated(tmp_path):
    records = tmp_path / "records.jsonl"
    records.write_text('{"id":"a"}\n{"id":"b"}\n', encoding="utf-8")
    base = ["scan", str(records), "--jsonl", "--minimum-accepted", "1"]
    for extra in (
        ["--report", str(records)],
        ["--accepted-output", str(records)],
        ["--report", str(tmp_path / "same"), "--accepted-output", str(tmp_path / "same")],
        ["--report", str(tmp_path / "missing" / "r.json")],
    ):
        with pytest.raises(SystemExit) as excinfo:
            main([*base, *extra])
        assert excinfo.value.code == 2
    assert records.read_text(encoding="utf-8").count("\n") == 2


def test_cli_failed_run_removes_stale_outputs(tmp_path):
    bad = tmp_path / "bad.jsonl"
    bad.write_text('{"id":"a"}\nnot json\n', encoding="utf-8")
    report = tmp_path / "report.json"
    accepted = tmp_path / "accepted.jsonl"
    report.write_text("previous", encoding="utf-8")
    accepted.write_text("previous", encoding="utf-8")
    with pytest.raises(ValueError):
        main(["scan", str(bad), "--jsonl", "--minimum-accepted", "1", "--report", str(report), "--accepted-output", str(accepted)])
    assert not report.exists() and not accepted.exists()
    assert [p.name for p in tmp_path.iterdir() if p.name.startswith(".dri-")] == []
