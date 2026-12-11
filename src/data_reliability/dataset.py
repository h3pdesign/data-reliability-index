"""Dataset-level gates: declare how much reliable data a use requires, and fail closed."""

from __future__ import annotations

import hashlib
from collections.abc import Iterable
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field, PrivateAttr, field_validator

from .core import FINGERPRINT_VERSION, DataTier, ReliabilityMetadata, ReliabilityPolicy, ReliableData, _fingerprint
from .scanner import ReliabilityProfile, compute_trace_hash

_POLICY_GATES = (
    ("score", "score_passed"),
    ("tier", "tier_passed"),
    ("timestamp", "timestamp_passed"),
    ("reference", "reference_passed"),
    ("validation", "validation_passed"),
    ("evidence", "evidence_passed"),
)
GATE_NAMES = tuple(name for name, _ in _POLICY_GATES) + ("trace_hash",)


class DatasetRequirement(BaseModel):
    """A declared, citable threshold for using a dataset.

    Combines the per-record ``policy``, the scoring ``profile`` every record must have
    been scored with, and the minimum amount of accepted data the intended use needs.
    Each record's score and tier are re-derived from its evidence under ``profile``;
    stored scores are never trusted. Declare the requirement before inspecting
    results and publish its ``fingerprint()`` alongside them.
    """

    model_config = ConfigDict(frozen=True)

    policy: ReliabilityPolicy
    minimum_accepted: int = Field(ge=1, description="Minimum number of accepted records required.")
    minimum_acceptance_rate: Optional[float] = Field(
        default=None, ge=0.0, le=1.0,
        description="Optional minimum share of assessed records that must be accepted.",
    )
    profile: ReliabilityProfile = Field(description="Scoring profile used to re-derive every record's score and tier.")
    purpose: str = Field(default="", max_length=512, description="What the dataset will be used for.")

    _declared_policy_fingerprint: str = PrivateAttr(default="")

    @field_validator("policy", "profile")
    @classmethod
    def _detach(cls, value: Any) -> Any:
        # Copy so later edits to the caller's objects cannot change this requirement.
        return value.model_copy(deep=True)

    def model_post_init(self, __context: Any) -> None:
        self._declared_policy_fingerprint = self._nested_fingerprint()

    def _nested_fingerprint(self) -> str:
        return _fingerprint("DatasetRequirementNested", {
            "policy": self.policy.model_dump(mode="json"), "profile": self.profile.model_dump(mode="json"),
        })

    def fingerprint(self) -> str:
        """Return a SHA-256 fingerprint of every field, including the policy, full profile, and purpose."""
        return _fingerprint("DatasetRequirement", self.model_dump(mode="json"))

    def ensure_unmodified(self) -> None:
        """Raise ``ValueError`` if the nested policy or profile was changed after the requirement was declared."""
        if self._nested_fingerprint() != self._declared_policy_fingerprint:
            raise ValueError("requirement policy or profile was modified after the requirement was declared")


class DatasetReport(BaseModel):
    """Aggregate outcome of applying a ``DatasetRequirement`` to a dataset."""

    requirement: DatasetRequirement
    requirement_fingerprint: str
    policy_fingerprint: str
    total: int = Field(ge=0)
    accepted: int = Field(ge=0)
    rejected: int = Field(ge=0)
    acceptance_rate: float = Field(ge=0.0, le=1.0, description="Unrounded share of assessed records accepted.")
    accepted_by_tier: dict[str, int] = Field(default_factory=dict)
    mean_accepted_score: Optional[float] = None
    failed_gates: dict[str, int] = Field(
        default_factory=dict,
        description="Rejected records per gate; a record can fail several gates.",
    )
    accepted_set_hash: Optional[str] = Field(
        default=None,
        description=(
            "SHA-256 over the sorted (trace hash, evidence hash) pairs of accepted records; "
            "identifies the accepted set by value, source, and evidence."
        ),
    )
    fingerprint_version: int = Field(default=FINGERPRINT_VERSION, description="Format version of the fingerprints.")
    sufficient: bool
    reasons: list[str] = Field(default_factory=list)


class RejectedRecord(BaseModel):
    """A record that did not pass, with the gates it failed."""

    record: ReliableData
    failed_gates: list[str]


class DatasetAssessment(BaseModel):
    """Accepted records, rejected records, and the dataset report."""

    accepted: list[ReliableData]
    rejected: list[RejectedRecord]
    report: DatasetReport


class InsufficientReliableDataError(ValueError):
    """Raised when too little data passes a declared requirement to proceed."""

    def __init__(self, report: DatasetReport) -> None:
        self.report = report
        super().__init__("; ".join(report.reasons) or "insufficient reliable data")


class DatasetTally:
    """Streaming counter for a declared requirement.

    Call ``add`` once per record, then ``report``. Each record is re-assessed under
    ``requirement.policy``; stored or earlier decisions are never trusted.
    """

    def __init__(self, requirement: DatasetRequirement) -> None:
        requirement.ensure_unmodified()
        self.requirement = requirement
        self.total = 0
        self._score_sum = 0
        self._by_tier = {tier.name: 0 for tier in DataTier}
        self._failed_gates = {name: 0 for name in GATE_NAMES}
        self._accepted_hashes: list[str] = []

    def add(self, metadata: ReliabilityMetadata, *, trace_hash_ok: bool = True) -> list[str]:
        """Assess one record and return the gates it failed (empty when accepted)."""
        requirement = self.requirement
        decision = requirement.policy.assess(metadata, requirement.profile)
        failed = [name for name, attribute in _POLICY_GATES if getattr(decision, attribute) is not True]
        if not trace_hash_ok:
            failed.append("trace_hash")
        self.total += 1
        if failed:
            for name in failed:
                self._failed_gates[name] += 1
        else:
            self._score_sum += metadata.score
            self._by_tier[metadata.tier.name] += 1
            self._accepted_hashes.append(f"{metadata.trace_hash}:{metadata.evidence_hash or ''}")
        return failed

    def report(self) -> DatasetReport:
        requirement = self.requirement
        requirement.ensure_unmodified()
        accepted = len(self._accepted_hashes)
        rate = accepted / self.total if self.total else 0.0
        reasons: list[str] = []
        if self.total == 0:
            reasons.append("dataset is empty")
        if accepted < max(requirement.minimum_accepted, 1):
            reasons.append(f"{accepted} accepted records is below required minimum {requirement.minimum_accepted}")
        if requirement.minimum_acceptance_rate is not None and rate < requirement.minimum_acceptance_rate:
            reasons.append(
                f"acceptance rate {accepted}/{self.total} ({rate!r}) is below required minimum "
                f"{requirement.minimum_acceptance_rate!r}"
            )
        set_hash = None
        if accepted:
            set_hash = hashlib.sha256("\n".join(sorted(self._accepted_hashes)).encode("utf-8")).hexdigest()
        return DatasetReport(
            requirement=requirement,
            requirement_fingerprint=requirement.fingerprint(),
            policy_fingerprint=requirement.policy.fingerprint(),
            total=self.total,
            accepted=accepted,
            rejected=self.total - accepted,
            acceptance_rate=rate,
            accepted_by_tier=dict(self._by_tier),
            mean_accepted_score=self._score_sum / accepted if accepted else None,
            failed_gates=dict(self._failed_gates),
            accepted_set_hash=set_hash,
            sufficient=not reasons,
            reasons=reasons,
        )


def summarize_metadata(
    metadata: Iterable[ReliabilityMetadata], requirement: DatasetRequirement,
) -> DatasetReport:
    """Build a ``DatasetReport`` from reliability metadata in one streaming pass.

    Payloads are not available here, so trace hashes are not re-verified; use
    ``assess_dataset`` when the values are at hand.
    """
    tally = DatasetTally(requirement)
    for item in metadata:
        tally.add(item)
    return tally.report()


def assess_dataset(
    items: Iterable[ReliableData], requirement: DatasetRequirement, *, verify_trace_hash: bool = True,
) -> DatasetAssessment:
    """Apply a declared requirement to a dataset without raising.

    With ``verify_trace_hash`` (the default), a record whose value no longer matches
    its stored trace hash is rejected. Use ``report.sufficient`` to decide whether
    the analysis may proceed, or call ``require_reliable_dataset`` to fail closed.
    """
    tally = DatasetTally(requirement)
    accepted: list[ReliableData] = []
    rejected: list[RejectedRecord] = []
    for item in items:
        trace_ok = not verify_trace_hash or _trace_hash_matches(item)
        failed = tally.add(item.reliability, trace_hash_ok=trace_ok)
        if failed:
            rejected.append(RejectedRecord(record=item, failed_gates=failed))
        else:
            accepted.append(item)
    return DatasetAssessment(accepted=accepted, rejected=rejected, report=tally.report())


def require_reliable_dataset(
    items: Iterable[ReliableData], requirement: DatasetRequirement, *, verify_trace_hash: bool = True,
) -> list[ReliableData]:
    """Return only accepted records, or raise ``InsufficientReliableDataError``.

    This is the fail-closed gate: when the declared requirement is not met, no
    records are returned, so a pipeline cannot silently continue with less data
    or fall back to rejected records.
    """
    assessment = assess_dataset(items, requirement, verify_trace_hash=verify_trace_hash)
    if not assessment.report.sufficient:
        raise InsufficientReliableDataError(assessment.report)
    return assessment.accepted


def report_to_document(report: DatasetReport) -> dict[str, Any]:
    """Return a JSON-friendly dataset report for logs, manifests, or publications."""
    return report.model_dump(mode="json")


def _trace_hash_matches(item: ReliableData) -> bool:
    try:
        return compute_trace_hash(item.unchecked_value(), item.reliability.source_id) == item.reliability.trace_hash
    except (TypeError, ValueError):
        return False
