from __future__ import annotations

import hashlib
import json
from enum import IntEnum
from typing import TYPE_CHECKING, Any, List, Optional

from pydantic import BaseModel, Field, PrivateAttr, model_serializer, model_validator

if TYPE_CHECKING:
    from .scanner import ReliabilityProfile


class DataTier(IntEnum):
    TIER_1 = 1
    TIER_2 = 2
    TIER_3 = 3


class ReliabilityMetadata(BaseModel):
    score: int = Field(ge=0, le=100, description="Overall reliability score (0-100)")
    tier: DataTier
    source_id: str = Field(min_length=1, max_length=512)
    trace_hash: str = Field(min_length=1, max_length=128)
    profile_name: str = Field(default="default", min_length=1, max_length=128)
    profile_version: str = Field(default="1", min_length=1, max_length=64)
    evidence_hash: Optional[str] = Field(default=None, min_length=1, max_length=128)
    evidence_snapshot: Optional[dict[str, Any]] = None
    timestamp_verified: bool = False
    calibration_version: Optional[str] = None
    evidence_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    uncertainty: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    measurement_accuracy: float = Field(default=0.0, ge=0.0, le=1.0)
    temporal_integrity: float = Field(default=0.0, ge=0.0, le=1.0)
    contextual_consistency: float = Field(default=0.0, ge=0.0, le=1.0)
    methodological_transparency: float = Field(default=0.0, ge=0.0, le=1.0)
    tamper_resistance: float = Field(default=0.0, ge=0.0, le=1.0)
    environmental_stability: float = Field(default=0.0, ge=0.0, le=1.0)
    operator_confidence: float = Field(default=0.0, ge=0.0, le=1.0)
    notes: List[str] = Field(default_factory=list)


class ReliableData(BaseModel):
    """A value sealed together with its reliability metadata.

    The value is not exposed as an attribute. Obtain it through a policy check,
    ``data.resolve(policy, profile)``, which re-derives the score from the stored
    evidence before releasing it. ``unchecked_value()`` bypasses every check and is
    meant only for audit logs, quarantine, and storage.
    Serialization (``model_dump``/``model_validate``) still carries ``value``.
    """

    reliability: ReliabilityMetadata
    _value: Any = PrivateAttr(default=None)

    @model_validator(mode="wrap")
    @classmethod
    def _capture_value(cls, data: Any, handler: Any) -> "ReliableData":
        if isinstance(data, ReliableData):
            return handler(data)
        if not isinstance(data, dict) or "value" not in data:
            raise ValueError("ReliableData requires a 'value' and 'reliability'")
        value = data["value"]
        instance = handler({key: item for key, item in data.items() if key != "value"})
        instance._value = value
        return instance

    @model_serializer(mode="wrap")
    def _serialize_value(self, handler: Any) -> dict[str, Any]:
        return {"value": self._value, **handler(self)}

    def resolve(self, policy: "ReliabilityPolicy", profile: "ReliabilityProfile") -> Optional[Any]:
        """Return the value only if it passes ``policy`` with evidence verified under ``profile``."""
        return policy.resolve(self, profile)

    def unchecked_value(self) -> Any:
        """Return the value without any reliability check. Use only for audit, quarantine, or storage."""
        return self._value


class ReliabilityDecision(BaseModel):
    accepted: bool
    score_passed: bool
    tier_passed: bool
    timestamp_passed: bool
    reference_passed: bool = True
    validation_passed: bool = True
    evidence_passed: Optional[bool] = Field(
        default=None,
        description="True/False when the score and tier were re-derived from the evidence snapshot; None when not checked.",
    )
    policy: "ReliabilityPolicy"
    metadata: ReliabilityMetadata
    reasons: list[str] = Field(default_factory=list)


class ReliabilityPolicy(BaseModel):
    minimum_score: int = Field(ge=0, le=100)
    maximum_tier: DataTier
    require_timestamp_verified: bool = True
    require_reference_checks: bool = False

    def assess(self, meta: ReliabilityMetadata, profile: Optional["ReliabilityProfile"] = None) -> ReliabilityDecision:
        """Assess metadata against this policy.

        With ``profile``, the stored score, tier, timestamp flag, and evidence hash are
        re-derived from the evidence snapshot under that profile, and any mismatch
        rejects the record. Without it, the stored score is taken as given
        (``evidence_passed`` is ``None``).
        """
        score_passed = meta.score >= self.minimum_score
        tier_passed = meta.tier <= self.maximum_tier
        timestamp_passed = meta.timestamp_verified or not self.require_timestamp_verified
        reference_status = (meta.evidence_snapshot or {}).get("reference_checks_passed")
        reference_passed = (reference_status is None or reference_status is True) and (
            not self.require_reference_checks or reference_status is True
        )
        snapshot = meta.evidence_snapshot or {}
        failed_checks = [
            name for name in ("required_fields_passed", "integrity_checks_passed")
            if snapshot.get(name) is not None and snapshot.get(name) is not True
        ]
        validation_passed = not failed_checks
        evidence_problems: list[str] = []
        evidence_passed: Optional[bool] = None
        if profile is not None:
            from .scanner import verify_metadata

            evidence_problems = verify_metadata(meta, profile)
            evidence_passed = not evidence_problems
        reasons: list[str] = []
        if not score_passed:
            reasons.append(f"score {meta.score} is below required minimum {self.minimum_score}")
        if not tier_passed:
            reasons.append(f"tier {meta.tier.name} is above allowed maximum {self.maximum_tier.name}")
        if not timestamp_passed:
            reasons.append("timestamp verification is required")
        if not reference_passed:
            reasons.append("reference checks failed" if reference_status is False else "passing reference checks are required (missing evidence)")
        for name in failed_checks:
            reasons.append(f"{name}: check failed or result is invalid")
        for problem in evidence_problems:
            reasons.append(f"evidence verification: {problem}")
        return ReliabilityDecision(
            accepted=score_passed and tier_passed and timestamp_passed and reference_passed and validation_passed
            and evidence_passed is not False,
            score_passed=score_passed,
            tier_passed=tier_passed,
            timestamp_passed=timestamp_passed,
            reference_passed=reference_passed,
            validation_passed=validation_passed,
            evidence_passed=evidence_passed,
            policy=self,
            metadata=meta,
            reasons=reasons,
        )

    def fingerprint(self) -> str:
        """Return a SHA-256 fingerprint identifying this policy's thresholds.

        Cite it next to results so readers can identify which acceptance thresholds
        were applied. It does not prove when the thresholds were chosen.
        """
        return _fingerprint("ReliabilityPolicy", self.model_dump(mode="json"))

    def allows(self, meta: ReliabilityMetadata, profile: Optional["ReliabilityProfile"] = None) -> bool:
        return self.assess(meta, profile).accepted

    def resolve(self, data: ReliableData, profile: "ReliabilityProfile") -> Optional[Any]:
        """Release the sealed value only if it passes with verified evidence and an intact trace hash.

        Returns ``None`` when the record fails the policy, its stored score does not follow
        from its evidence under ``profile``, or its value no longer matches its trace hash.
        """
        if profile is None:
            raise TypeError("resolve() requires a scoring profile to verify the stored evidence")
        if not self.allows(data.reliability, profile):
            return None
        from .scanner import compute_trace_hash

        value = data.unchecked_value()
        try:
            intact = compute_trace_hash(value, data.reliability.source_id) == data.reliability.trace_hash
        except (TypeError, ValueError):
            intact = False
        return value if intact else None

    def filter(self, items: list[ReliableData], profile: Optional["ReliabilityProfile"] = None) -> list[ReliableData]:
        return [item for item in items if self.allows(item.reliability, profile)]


FINGERPRINT_VERSION = 1


def _fingerprint(kind: str, payload: Any) -> str:
    # Versioned envelope: a future format change bumps FINGERPRINT_VERSION instead of silently changing hashes.
    envelope = {"kind": kind, "fingerprint_version": FINGERPRINT_VERSION, "data": payload}
    encoded = json.dumps(envelope, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()
