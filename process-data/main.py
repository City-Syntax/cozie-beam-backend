"""Process service: receives Pub/Sub push messages and writes rows to BigQuery.

Changes from upstream:
- Timestamps in other formats no longer crash the service. A record whose time
  cannot be read is stored with the server receive time; the original text is
  kept in ``time_raw``.
- A malformed record (missing keys, bad JSON) is logged and acknowledged, so
  Pub/Sub does not redeliver it forever. Only BigQuery failures return 500;
  those are retried, and the subscription's dead-letter topic catches any that
  keep failing.
- Each row gets an insertId derived from the Pub/Sub message id, so a redelivered
  message is not stored twice (best-effort de-duplication by BigQuery).

Environment:
    BQ_DATASET  dataset name (default ``survey_data``)
    BQ_TABLE    table name (default ``surveys``)
"""

import base64
import json
import logging
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from google.cloud import bigquery

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("process")

app = FastAPI()

bq_client = bigquery.Client()
dataset_id = os.environ.get("BQ_DATASET", "survey_data")
table_id = os.environ.get("BQ_TABLE", "surveys")
table_ref = f"{bq_client.project}.{dataset_id}.{table_id}"

# Formats seen from the app ("yyyy-MM-dd'T'HH:mm:ss.SSSZ" -> 2025-09-04T09:23:39.325+1000)
# and close variants. fromisoformat() handles most others.
TIME_FORMATS = (
    "%Y-%m-%dT%H:%M:%S.%f%z",
    "%Y-%m-%dT%H:%M:%S%z",
    "%Y-%m-%d %H:%M:%S.%f%z",
    "%Y-%m-%d %H:%M:%S%z",
)


def parse_time(ts: Any) -> Optional[str]:
    """Return an RFC 3339 string BigQuery accepts, or None if ``ts`` is unreadable."""
    if not isinstance(ts, str) or not ts.strip():
        return None
    text = ts.strip().replace("Z", "+00:00")
    for fmt in TIME_FORMATS:
        try:
            return datetime.strptime(text, fmt).isoformat()
        except ValueError:
            pass
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        return None
    if dt.tzinfo is None:  # no offset: we cannot know the zone, so do not guess
        return None
    return dt.isoformat()


def to_row(r: Dict[str, Any], received_at: str) -> Dict[str, Any]:
    """Map one app record to a BigQuery row. Raises KeyError/TypeError if malformed."""
    tags = r["tags"]
    parsed = parse_time(r.get("time"))
    return {
        "time": parsed or received_at,
        "time_raw": None if parsed else str(r.get("time")),
        "received_at": received_at,
        "experiment_id": str(r["measurement"]),
        "participant_id": str(tags["id_participant"]),
        "tags": json.dumps(tags),
        "fields": json.dumps(r["fields"]),
    }


@app.post("/")
async def pubsub_push(request: Request) -> Any:
    """Entry point for the Pub/Sub push subscription."""
    try:
        envelope = await request.json()
        message = envelope["message"]
        message_id = str(message.get("messageId") or message.get("message_id") or "")
        data = base64.b64decode(message.get("data", "")).decode("utf-8")
        record = json.loads(data)
    except Exception as e:  # noqa: BLE001
        # Unreadable envelope or payload: retrying will not help, so acknowledge it.
        log.error("Dropping unreadable message: %s", e)
        return JSONResponse({"status": "dropped", "reason": str(e)}, status_code=200)

    records = record if isinstance(record, list) else [record]
    fallback_received = datetime.now(timezone.utc).isoformat()

    rows: List[Dict[str, Any]] = []
    row_ids: List[str] = []
    for i, r in enumerate(records):
        try:
            received_at = parse_time(r.get("received_at")) or fallback_received
            rows.append(to_row(r, received_at))
            row_ids.append(f"{message_id}-{i}" if message_id else None)
        except (KeyError, TypeError, AttributeError) as e:
            log.error("Dropping malformed record (missing %s): %s", e, json.dumps(r)[:500])

    if not rows:
        return {"status": "ok", "stored": 0}

    errors = bq_client.insert_rows_json(
        table_ref, rows, row_ids=row_ids if all(row_ids) else None
    )
    if errors:
        log.error("BigQuery errors: %s", errors)
        raise HTTPException(status_code=500, detail="BigQuery insert failed")

    return {"status": "ok", "stored": len(rows)}


@app.get("/health", status_code=200)
def health() -> dict:
    """Health check endpoint."""
    return {"status": "healthy"}
