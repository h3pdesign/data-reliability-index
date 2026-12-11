from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from data_reliability import DataTier, ReliabilityMetadata, ReliabilityPolicy, compute_trace_hash, default_profile

app = FastAPI(title="Data Reliability API")

STRICT_POLICY = ReliabilityPolicy(minimum_score=90, maximum_tier=DataTier.TIER_2)
PROFILE = default_profile()

class IngestionPayload(BaseModel):
    sensor_id: str
    value: float
    reliability: ReliabilityMetadata

@app.post("/ingest")
def ingest_data(payload: IngestionPayload):
    # Passing the profile re-derives the score from the submitted evidence instead of trusting it.
    decision = STRICT_POLICY.assess(payload.reliability, PROFILE)
    if not decision.accepted:
        raise HTTPException(status_code=422, detail={"rejected": True, "reasons": decision.reasons})
    # The metadata must belong to this exact value and source.
    if compute_trace_hash(payload.value, payload.reliability.source_id) != payload.reliability.trace_hash:
        raise HTTPException(status_code=422, detail={"rejected": True, "reasons": ["value does not match trace hash"]})
    return {"status": "accepted", "stored_value": payload.value}
