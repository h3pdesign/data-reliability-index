from __future__ import annotations

import hashlib
import hmac
import json
import math
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any, Optional, Union

from pydantic import BaseModel, Field, field_validator

from .core import DataTier, ReliableData, ReliabilityMetadata

if TYPE_CHECKING:
    from .reference import ReferenceValue

EVIDENCE_FIELDS = (
    "completeness",
    "consistency",
    "provenance",
    "cryptographic_verification",
    "calibration",
    "schema_compliance",
    "anomaly_detection",
    "duplicate_detection",
    "metadata_quality",
)


class ValidationEvidence(BaseModel):
    """Evidence for one record. Every check defaults to unproven: ``0.0`` and an unverified timestamp.

    Set only the values your validators actually established; anything omitted counts against the record.
    """

    completeness: float = Field(default=0.0, ge=0.0, le=1.0)
    consistency: float = Field(default=0.0, ge=0.0, le=1.0)
    provenance: float = Field(default=0.0, ge=0.0, le=1.0)
    cryptographic_verification: float = Field(default=0.0, ge=0.0, le=1.0)
    calibration: float = Field(default=0.0, ge=0.0, le=1.0)
    schema_compliance: float = Field(default=0.0, ge=0.0, le=1.0)
    anomaly_detection: float = Field(default=0.0, ge=0.0, le=1.0)
    duplicate_detection: float = Field(default=0.0, ge=0.0, le=1.0)
    metadata_quality: float = Field(default=0.0, ge=0.0, le=1.0)
    timestamp_verified: bool = False
    calibration_version: Optional[str] = None
    reference_checks_passed: Optional[bool] = None
    required_fields_passed: Optional[bool] = None
    integrity_checks_passed: Optional[bool] = None
    reference_comparisons: list[dict[str, Any]] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)

    @classmethod
    def unverified(cls, **overrides: Any) -> "ValidationEvidence":
        """Return evidence where every check is unproven, with ``overrides`` applied.

        Equivalent to ``ValidationEvidence(**overrides)`` but rejects unknown field
        names, so a misspelled check cannot be silently dropped.
        """
        unknown = sorted(set(overrides) - set(cls.model_fields))
        if unknown:
            raise ValueError(f"Unknown evidence fields: {', '.join(unknown)}")
        values: dict[str, Any] = {name: 0.0 for name in EVIDENCE_FIELDS}
        values["timestamp_verified"] = False
        values.update(overrides)
        return cls.model_validate(values)


class ReliabilityWeights(BaseModel):
    completeness: float = 0.12
    consistency: float = 0.12
    provenance: float = 0.16
    cryptographic_verification: float = 0.14
    calibration: float = 0.10
    schema_compliance: float = 0.12
    anomaly_detection: float = 0.10
    duplicate_detection: float = 0.06
    metadata_quality: float = 0.08

    @field_validator("*")
    @classmethod
    def validate_weight(cls, value: float) -> float:
        if not math.isfinite(value) or value < 0.0:
            raise ValueError("Reliability weights must be finite and non-negative.")
        return value

    def normalized(self) -> dict[str, float]:
        values = self.model_dump()
        total = sum(values.values())
        if not math.isfinite(total) or total <= 0:
            raise ValueError("Reliability weights must sum to a finite positive number.")
        return {key: value / total for key, value in values.items()}


class TierCriterion(BaseModel):
    minimum_score: int = Field(ge=0, le=100)
    minimum_evidence: dict[str, float] = Field(default_factory=dict)
    require_timestamp_verified: bool = True
    description: str = ""

    @field_validator("minimum_evidence")
    @classmethod
    def validate_minimum_evidence(cls, value: dict[str, float]) -> dict[str, float]:
        unknown_fields = sorted(set(value) - set(EVIDENCE_FIELDS))
        if unknown_fields:
            raise ValueError(f"Unknown evidence fields: {', '.join(unknown_fields)}")
        invalid = {field: threshold for field, threshold in value.items() if not math.isfinite(threshold) or threshold < 0.0 or threshold > 1.0}
        if invalid:
            details = ", ".join(f"{field}={threshold}" for field, threshold in invalid.items())
            raise ValueError(f"Evidence thresholds must be between 0.0 and 1.0: {details}")
        return value

    def allows(self, score: int, evidence: ValidationEvidence) -> bool:
        if score < self.minimum_score:
            return False
        if self.require_timestamp_verified and not evidence.timestamp_verified:
            return False
        values = evidence.model_dump()
        return all(float(values[field]) >= threshold for field, threshold in self.minimum_evidence.items())


class ReliabilityProfile(BaseModel):
    name: str
    description: str
    version: str = "1"
    weights: ReliabilityWeights = Field(default_factory=ReliabilityWeights)
    tier_1: TierCriterion
    tier_2: TierCriterion

    def assign_tier(self, score: int, evidence: ValidationEvidence) -> DataTier:
        if self.tier_1.allows(score, evidence):
            return DataTier.TIER_1
        if self.tier_2.allows(score, evidence):
            return DataTier.TIER_2
        return DataTier.TIER_3


def default_profile() -> ReliabilityProfile:
    return ReliabilityProfile(
        name="default",
        description="General-purpose reliability scoring for API, analytics, and application data.",
        weights=ReliabilityWeights(),
        tier_1=TierCriterion(
            minimum_score=90,
            minimum_evidence={
                "provenance": 0.9,
                "cryptographic_verification": 0.9,
                "schema_compliance": 0.9,
            },
        ),
        tier_2=TierCriterion(
            minimum_score=70,
            minimum_evidence={
                "provenance": 0.5,
                "schema_compliance": 0.6,
            },
            require_timestamp_verified=False,
        ),
    )


def scientific_profile() -> ReliabilityProfile:
    return ReliabilityProfile(
        name="scientific",
        description="Stricter scoring for research data where calibration, provenance, and reproducibility matter.",
        weights=ReliabilityWeights(
            completeness=0.10,
            consistency=0.12,
            provenance=0.18,
            cryptographic_verification=0.12,
            calibration=0.16,
            schema_compliance=0.10,
            anomaly_detection=0.12,
            duplicate_detection=0.04,
            metadata_quality=0.06,
        ),
        tier_1=TierCriterion(
            minimum_score=95,
            minimum_evidence={
                "completeness": 0.95,
                "consistency": 0.90,
                "provenance": 0.95,
                "cryptographic_verification": 0.80,
                "calibration": 0.90,
                "schema_compliance": 0.95,
                "anomaly_detection": 0.90,
                "metadata_quality": 0.85,
            },
        ),
        tier_2=TierCriterion(
            minimum_score=80,
            minimum_evidence={
                "completeness": 0.80,
                "consistency": 0.75,
                "provenance": 0.75,
                "calibration": 0.60,
                "schema_compliance": 0.80,
                "metadata_quality": 0.70,
            },
        ),
    )


def climate_record_profile() -> ReliabilityProfile:
    return ReliabilityProfile(
        name="climate-record",
        description="Scientific profile for weather and climate record data, emphasizing calibrated instruments and station metadata.",
        weights=ReliabilityWeights(
            completeness=0.10,
            consistency=0.15,
            provenance=0.17,
            cryptographic_verification=0.08,
            calibration=0.20,
            schema_compliance=0.08,
            anomaly_detection=0.14,
            duplicate_detection=0.03,
            metadata_quality=0.05,
        ),
        tier_1=TierCriterion(
            minimum_score=96,
            minimum_evidence={
                "completeness": 0.95,
                "consistency": 0.95,
                "provenance": 0.95,
                "calibration": 0.95,
                "schema_compliance": 0.90,
                "anomaly_detection": 0.95,
                "metadata_quality": 0.85,
            },
        ),
        tier_2=TierCriterion(
            minimum_score=82,
            minimum_evidence={
                "completeness": 0.85,
                "consistency": 0.80,
                "provenance": 0.80,
                "calibration": 0.70,
                "schema_compliance": 0.80,
                "anomaly_detection": 0.75,
                "metadata_quality": 0.70,
            },
        ),
    )


def compute_trace_hash(value: Any, source_id: str) -> str:
    payload = {"source_id": source_id, "value": value}
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def compute_evidence_hash(evidence: ValidationEvidence) -> str:
    encoded = json.dumps(evidence.model_dump(mode="json"), sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


SecretValue = Union[str, bytes]


def compute_hmac_signature(value: Any, source_id: str, secret: SecretValue) -> str:
    payload = {"source_id": source_id, "value": value}
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str).encode("utf-8")
    secret_bytes = secret.encode("utf-8") if isinstance(secret, str) else secret
    return hmac.new(secret_bytes, encoded, hashlib.sha256).hexdigest()


def verify_hmac_signature(value: Any, source_id: str, secret: SecretValue, signature: str) -> bool:
    expected = compute_hmac_signature(value, source_id, secret)
    return hmac.compare_digest(expected, signature)


def verify_metadata(metadata: ReliabilityMetadata, profile: ReliabilityProfile) -> list[str]:
    """Re-derive a record's score from its stored evidence and return every mismatch.

    Checks that the record names ``profile`` (name and version), that its evidence
    snapshot is present and matches its evidence hash, and that scoring that
    evidence with the profile reproduces the stored score, tier, and timestamp
    flag. An empty list means the stored values are consistent with the evidence.
    It does not prove the evidence itself is true.
    """
    problems: list[str] = []
    if metadata.profile_name != profile.name or metadata.profile_version != profile.version:
        problems.append(
            f"scored by profile {metadata.profile_name} v{metadata.profile_version}, "
            f"expected {profile.name} v{profile.version}"
        )
    if metadata.evidence_snapshot is None:
        problems.append("evidence snapshot is missing")
        return problems
    try:
        evidence = ValidationEvidence.model_validate(metadata.evidence_snapshot)
    except ValueError:
        problems.append("evidence snapshot is invalid")
        return problems
    if metadata.evidence_hash != compute_evidence_hash(evidence):
        problems.append("evidence hash does not match the evidence snapshot")
    scanner = ReliabilityScanner(profile=profile)
    score = scanner.score(evidence)
    if score != metadata.score:
        problems.append(f"stored score {metadata.score} does not match recomputed score {score}")
    tier = scanner.assign_tier(score, evidence)
    if tier != metadata.tier:
        problems.append(f"stored tier {metadata.tier.name} does not match recomputed tier {tier.name}")
    if evidence.timestamp_verified != metadata.timestamp_verified:
        problems.append("stored timestamp flag does not match the evidence snapshot")
    return problems


class ReliabilityScanner:
    def __init__(
        self,
        weights: Optional[ReliabilityWeights] = None,
        profile: Optional[ReliabilityProfile] = None,
    ) -> None:
        selected_profile = profile or default_profile()
        if weights is not None and weights != selected_profile.weights:
            # Custom weights are a different scoring model; label records so they can be verified.
            digest = hashlib.sha256(
                json.dumps(weights.model_dump(), sort_keys=True).encode("utf-8"),
            ).hexdigest()[:12]
            selected_profile = selected_profile.model_copy(update={
                "weights": weights,
                "version": f"{selected_profile.version}+weights-{digest}",
            })
        self.profile = selected_profile
        self.weights = selected_profile.weights

    def scan(
        self,
        value: Any,
        source_id: str,
        evidence: Optional[ValidationEvidence] = None,
        *,
        expected_trace_hash: Optional[str] = None,
        expected_signature: Optional[str] = None,
        signing_secret: Optional[SecretValue] = None,
        required_fields: Optional[Sequence[str]] = None,
        references: Optional[Sequence[ReferenceValue]] = None,
    ) -> ReliableData:
        if references is not None:
            from .reference import compare_to_references, evidence_from_reference_comparison

            if not references:
                raise ValueError("at least one reference value is required")
            try:
                comparison = compare_to_references(value, references)
            except (KeyError, TypeError, ValueError, OverflowError) as exc:
                evidence = evidence or ValidationEvidence.unverified()
                evidence = evidence.model_copy(update={
                    "reference_checks_passed": False,
                    "consistency": 0.0,
                    "anomaly_detection": 0.0,
                    "notes": [*evidence.notes, f"Reference comparison could not be evaluated: {exc}"],
                })
            else:
                evidence = evidence_from_reference_comparison(comparison, base=evidence)
        adjusted = self._adjust_evidence(
            value,
            source_id,
            evidence if evidence is not None else ValidationEvidence.unverified(),
            expected_trace_hash,
            expected_signature,
            signing_secret,
            required_fields,
        )
        trace_hash = compute_trace_hash(value, source_id)
        score = self.score(adjusted)
        tier = self.assign_tier(score, adjusted)
        evidence_snapshot = adjusted.model_dump(mode="json")
        confidence = self.evidence_confidence(adjusted)

        metadata = ReliabilityMetadata(
            score=score,
            tier=tier,
            source_id=source_id,
            trace_hash=trace_hash,
            profile_name=self.profile.name,
            profile_version=self.profile.version,
            evidence_hash=compute_evidence_hash(adjusted),
            evidence_snapshot=evidence_snapshot,
            timestamp_verified=adjusted.timestamp_verified,
            calibration_version=adjusted.calibration_version,
            evidence_confidence=confidence,
            uncertainty=round(1.0 - confidence, 4),
            measurement_accuracy=adjusted.schema_compliance,
            temporal_integrity=1.0 if adjusted.timestamp_verified else 0.0,
            contextual_consistency=adjusted.consistency,
            methodological_transparency=adjusted.provenance,
            tamper_resistance=adjusted.cryptographic_verification,
            environmental_stability=adjusted.anomaly_detection,
            operator_confidence=adjusted.metadata_quality,
            notes=adjusted.notes,
        )
        return ReliableData(value=value, reliability=metadata)

    def score(self, evidence: ValidationEvidence) -> int:
        raw_score = sum(
            float(getattr(evidence, name)) * weight * 100
            for name, weight in self.weights.normalized().items()
        )
        multiplier = 1.0 if evidence.timestamp_verified else 0.9
        return max(0, min(100, round(raw_score * multiplier)))

    def score_breakdown(self, evidence: ValidationEvidence) -> dict[str, Any]:
        weights = self.weights.normalized()
        values = evidence.model_dump()
        fields = {
            name: {
                "evidence": float(values[name]),
                "weight": weight,
                "contribution": float(values[name]) * weight * 100,
            }
            for name, weight in weights.items()
        }
        raw_score = sum(field["contribution"] for field in fields.values())
        timestamp_penalty_multiplier = 1.0 if evidence.timestamp_verified else 0.9
        adjusted_score = raw_score * timestamp_penalty_multiplier
        score = max(0, min(100, round(adjusted_score)))
        return {
            "profile": self.profile.name,
            "profile_version": self.profile.version,
            "fields": fields,
            "raw_score": raw_score,
            "timestamp_verified": evidence.timestamp_verified,
            "timestamp_penalty_multiplier": timestamp_penalty_multiplier,
            "score": score,
            "evidence_confidence": self.evidence_confidence(evidence),
            "uncertainty": self.uncertainty(evidence),
        }

    def evidence_confidence(self, evidence: ValidationEvidence) -> float:
        values = [float(getattr(evidence, field)) for field in EVIDENCE_FIELDS]
        return max(0.0, min(1.0, round(sum(values) / len(values), 4)))

    def uncertainty(self, evidence: ValidationEvidence) -> float:
        return round(1.0 - self.evidence_confidence(evidence), 4)

    def assign_tier(self, score: int, evidence: ValidationEvidence) -> DataTier:
        return self.profile.assign_tier(score, evidence)

    def tier_evaluation(self, evidence: ValidationEvidence) -> dict[str, Any]:
        score = self.score(evidence)
        return {
            "profile": self.profile.name,
            "score": score,
            "tier": self.assign_tier(score, evidence).name,
            "tier_1": self._criterion_status(self.profile.tier_1, score, evidence),
            "tier_2": self._criterion_status(self.profile.tier_2, score, evidence),
        }

    def _adjust_evidence(
        self,
        value: Any,
        source_id: str,
        evidence: ValidationEvidence,
        expected_trace_hash: Optional[str],
        expected_signature: Optional[str],
        signing_secret: Optional[SecretValue],
        required_fields: Optional[Sequence[str]],
    ) -> ValidationEvidence:
        update: dict[str, Any] = {}
        notes = list(evidence.notes)

        if evidence.reference_checks_passed is not None or evidence.reference_comparisons:
            # Validate comparisons against this payload, not a previously scanned value.
            from .reference import ReferenceComparison, compare_to_reference

            reference_passed = bool(evidence.reference_comparisons)
            for item in evidence.reference_comparisons:
                try:
                    stored = ReferenceComparison.model_validate(item)
                    actual = compare_to_reference(
                        value, stored.reference, tolerance=stored.tolerance, field=stored.field,
                    )
                    reference_passed = reference_passed and (
                        actual.observed == stored.observed and actual.passed and stored.passed
                        and actual.absolute_error == stored.absolute_error
                        and actual.relative_error == stored.relative_error
                        and actual.quality_score == stored.quality_score
                    )
                except (ValueError, TypeError, KeyError, OverflowError):
                    reference_passed = False
            update["reference_checks_passed"] = reference_passed and evidence.reference_checks_passed is not False
            if not update["reference_checks_passed"]:
                notes.append("Reference checks failed, are missing, or do not match the scanned value.")

        if required_fields is not None:
            missing = self._missing_fields(value, required_fields)
            update["required_fields_passed"] = not missing and evidence.required_fields_passed is not False
            if missing:
                update["completeness"] = min(evidence.completeness, 0.0)
                update["schema_compliance"] = min(evidence.schema_compliance, 0.0)
                notes.append(f"Missing required fields: {', '.join(missing)}")

        if expected_trace_hash is not None:
            actual = compute_trace_hash(value, source_id)
            update["integrity_checks_passed"] = actual == expected_trace_hash and evidence.integrity_checks_passed is not False
            if actual == expected_trace_hash:
                update["cryptographic_verification"] = max(evidence.cryptographic_verification, 1.0)
            else:
                update["cryptographic_verification"] = min(evidence.cryptographic_verification, 0.0)
                notes.append("Trace hash verification failed.")

        if expected_signature is not None:
            signature_passed = signing_secret is not None and verify_hmac_signature(
                value, source_id, signing_secret, expected_signature,
            )
            update["integrity_checks_passed"] = signature_passed and update.get(
                "integrity_checks_passed", evidence.integrity_checks_passed,
            ) is not False
            if signing_secret is None:
                update["cryptographic_verification"] = min(evidence.cryptographic_verification, 0.0)
                notes.append("Signature verification failed: signing secret is missing.")
            elif signature_passed:
                update["cryptographic_verification"] = min(update.get("cryptographic_verification", 1.0), 1.0)
            else:
                update["cryptographic_verification"] = min(evidence.cryptographic_verification, 0.0)
                notes.append("Signature verification failed.")

        if notes != evidence.notes:
            update["notes"] = notes
        if not update:
            return evidence
        return evidence.model_copy(update=update)

    def _missing_fields(self, value: Any, required_fields: Sequence[str]) -> list[str]:
        if not isinstance(value, Mapping):
            return list(required_fields)
        return [field for field in required_fields if field not in value or value[field] is None]

    def _criterion_status(
        self,
        criterion: TierCriterion,
        score: int,
        evidence: ValidationEvidence,
    ) -> dict[str, Any]:
        values = evidence.model_dump()
        failed_evidence = {
            field: {"actual": float(values[field]), "required": threshold}
            for field, threshold in criterion.minimum_evidence.items()
            if float(values[field]) < threshold
        }
        return {
            "allowed": criterion.allows(score, evidence),
            "minimum_score": criterion.minimum_score,
            "score_passed": score >= criterion.minimum_score,
            "timestamp_passed": evidence.timestamp_verified or not criterion.require_timestamp_verified,
            "failed_evidence": failed_evidence,
        }
