import os
import base64
import json
from fastapi import FastAPI, Request, HTTPException
from google.cloud import bigquery
from datetime import datetime
import logging
from typing import Any, Dict, List

app = FastAPI()

# BigQuery client
bq_client = bigquery.Client()
dataset_id = os.environ.get("BQ_DATASET", "survey_data")
table_id = os.environ.get("BQ_TABLE", "surveys")
table_ref = f"{bq_client.project}.{dataset_id}.{table_id}"


def normalise_time(ts: str) -> str:
    """Convert 2025-09-04T09:23:39.325+1000 -> 2025-09-04T09:23:39.325+10:00"""
    # Parse with %z to handle offsets like +1000
    dt = datetime.strptime(ts, "%Y-%m-%dT%H:%M:%S.%f%z")
    # Output in RFC 3339 (BigQuery-compatible)
    return dt.isoformat()


@app.post("/")
async def pubsub_push(request: Request) -> Dict[str, Any]:
    """Entry point for Pub/Sub push subscription.

    Receives a Pub/Sub message, decodes and validates the data,
    normalizes the time field, and inserts the record(s) into BigQuery.

    Returns
    -------
    dict
        Status of the operation.

    Raises
    ------
    HTTPException
        If the message is invalid or BigQuery insertion fails.

    Example
    -------
    >>> # Simulate a Pub/Sub push with a valid message
    >>> # Returns: {'status': 'ok'}
    """
    envelope = await request.json()

    if "message" not in envelope:
        logging.error("No Pub/Sub message received")
        raise HTTPException(status_code=400, detail="No Pub/Sub message received")

    pubsub_message = envelope["message"]
    data = base64.b64decode(pubsub_message.get("data", "")).decode("utf-8")

    try:
        record = json.loads(data)
    except Exception as e:
        logging.error(f"Invalid JSON: {e}")
        raise HTTPException(status_code=400, detail=f"Invalid JSON: {e}")

    logging.info(f"Received record: {record}")

    # Ensure records is a list
    records = record if isinstance(record, list) else [record]

    rows: List[Dict[str, Any]] = []
    for r in records:
        try:
            row = {
                "time": normalise_time(r["time"]),
                "experiment_id": r["measurement"],
                "participant_id": r["tags"]["id_participant"],
                "tags": json.dumps(r["tags"]),
                "fields": json.dumps(r["fields"]),
            }
            rows.append(row)
        except KeyError as e:
            logging.error(f"Missing key in record: {e}")
            raise HTTPException(status_code=400, detail=f"Missing key: {e}")

    # Insert into BigQuery
    errors = bq_client.insert_rows_json(table_ref, rows)
    if errors:
        logging.error(f"BigQuery errors: {errors}")
        raise HTTPException(status_code=500, detail=f"BigQuery errors: {errors}")

    return {"status": "ok"}


@app.get("/health", status_code=200)
def health() -> dict:
    """
    Health check endpoint.

    Returns
    -------
    dict
        Status of the service.

    Example
    -------
    >>> # GET /health
    >>> {"status": "healthy"}
    """
    return {"status": "healthy"}
