"""Test helpers that state evidence explicitly now that every check defaults to unproven."""

from data_reliability import ValidationEvidence

# What pre-0.8.0 ``ValidationEvidence()`` assumed: most checks passed, cryptographic
# verification and calibration not established, timestamp verified. Scoring tests use
# it to keep exercising the same evidence explicitly.
_CHECKED = dict(
    completeness=1.0,
    consistency=1.0,
    provenance=1.0,
    cryptographic_verification=0.0,
    calibration=0.0,
    schema_compliance=1.0,
    anomaly_detection=1.0,
    duplicate_detection=1.0,
    metadata_quality=1.0,
    timestamp_verified=True,
)


def checked_evidence(**overrides):
    """Evidence where the common checks passed, with ``overrides`` applied."""
    return ValidationEvidence(**{**_CHECKED, **overrides})
