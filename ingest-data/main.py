"""Ingest service: receives Cozie app uploads and queues them on Pub/Sub.

The Cozie iPhone app POSTs JSON (one record or a list) to the write URL it was
configured with, sending the write key in the ``x-api-key`` header. Records are
published to Pub/Sub unchanged, plus ``received_at`` (server time), and the
process-data service stores them in BigQuery.

Environment:
    GCP_PROJECT     project that owns the topic
    PUBSUB_TOPIC    topic name (default ``survey-ingest``)
    INGEST_API_KEYS comma-separated keys the app may send. Required: with no
                    keys configured every upload is refused.
"""

import hmac
import json
import logging
import os
from datetime import datetime, timezone
from typing import List, Optional, Union

from fastapi import FastAPI, Header, HTTPException, Request
from google.cloud import pubsub_v1
from pydantic import BaseModel, ConfigDict, ValidationError

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("ingest")

MAX_BODY_BYTES = 10 * 1024 * 1024  # HealthKit back-fills can be large


# --------- Pydantic models for validation ---------
class Tags(BaseModel):
    # Keep any extra tags the app adds in future versions.
    model_config = ConfigDict(extra="allow")

    id_participant: str
    id_password: str = ""
    id_onesignal: str = ""


class Payload(BaseModel):
    model_config = ConfigDict(extra="allow")

    time: str
    measurement: str
    tags: Tags
    fields: dict


# --------- FastAPI setup ---------
app = FastAPI()

project_id = os.environ.get("GCP_PROJECT", "")
topic_id = os.environ.get("PUBSUB_TOPIC", "survey-ingest")
publisher = pubsub_v1.PublisherClient()
topic_path = publisher.topic_path(project_id, topic_id)


def allowed_keys() -> List[str]:
    return [k.strip() for k in os.environ.get("INGEST_API_KEYS", "").split(",") if k.strip()]


def check_key(x_api_key: Optional[str]) -> None:
    keys = allowed_keys()
    if not keys:
        log.error("INGEST_API_KEYS is not configured; refusing uploads")
        raise HTTPException(status_code=503, detail="Service not configured.")
    if not x_api_key or not any(hmac.compare_digest(x_api_key, k) for k in keys):
        raise HTTPException(status_code=401, detail="Invalid API key.")


# --------- Routes ---------
@app.post("/")
@app.post("/ingest")
async def ingest(request: Request, x_api_key: Optional[str] = Header(default=None)):
    check_key(x_api_key)

    body = await request.body()
    if len(body) > MAX_BODY_BYTES:
        raise HTTPException(status_code=413, detail="Payload too large.")
    if not body.strip():
        # The app's push-notification logger sometimes posts an empty body.
        # Accept it so the app does not keep retrying; there is nothing to store.
        return {"status": "ignored", "count": 0}

    try:
        data = json.loads(body)
    except json.JSONDecodeError as e:
        raise HTTPException(status_code=400, detail=f"Invalid JSON: {e}")

    raw_records = data if isinstance(data, list) else [data]
    try:
        records = [Payload.model_validate(r) for r in raw_records]
    except ValidationError as e:
        log.warning("Rejected upload: %s", e.errors()[:3])
        raise HTTPException(status_code=422, detail=e.errors()[:3])

    received_at = datetime.now(timezone.utc).isoformat()
    try:
        futures = []
        for record in records:
            message = record.model_dump()
            message["received_at"] = received_at
            futures.append(publisher.publish(topic_path, json.dumps(message).encode("utf-8")))
        for f in futures:
            f.result(timeout=30)
    except Exception as e:  # noqa: BLE001 - report any publish failure as 500
        log.exception("Publish failed")
        raise HTTPException(status_code=500, detail=f"Could not queue data: {e}")

    return {"status": "ok", "count": len(records)}


@app.get("/health", status_code=200)
def health():
    """Health check endpoint."""
    return {"status": "healthy"}
