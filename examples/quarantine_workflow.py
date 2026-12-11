from data_reliability import DataTier, ReliabilityPolicy, ReliabilityScanner, ValidationEvidence, decision_to_document


scanner = ReliabilityScanner()
policy = ReliabilityPolicy(minimum_score=90, maximum_tier=DataTier.TIER_1)

rows = [
    {"id": "a", "temperature": 21.4, "unit": "celsius"},
    {"id": "b", "temperature": None, "unit": "celsius"},
]

trusted = []
quarantine = []

for row in rows:
    reliable = scanner.scan(
        row,
        source_id=row["id"],
        # Every check defaults to unproven; state only what your validators established.
        evidence=ValidationEvidence(
            completeness=1.0, consistency=1.0, provenance=1.0, cryptographic_verification=1.0,
            calibration=0.95, schema_compliance=1.0, anomaly_detection=1.0, duplicate_detection=1.0,
            metadata_quality=1.0, timestamp_verified=True,
        ),
        required_fields=["temperature", "unit"],
    )
    decision = policy.assess(reliable.reliability, scanner.profile)
    if decision.accepted:
        trusted.append(reliable.resolve(policy, scanner.profile))
    else:
        quarantine.append({"row": reliable.unchecked_value(), "decision": decision_to_document(decision)})

assert len(trusted) == 1
assert quarantine[0]["decision"]["accepted"] is False
