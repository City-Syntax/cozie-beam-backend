import os
import base64
import json
from fastapi import FastAPI, Request, HTTPException
from google.cloud import bigquery

app = FastAPI()

# BigQuery client
bq_client = bigquery.Client()
dataset_id = os.environ.get("BQ_DATASET", "survey_data")
table_id = os.environ.get("BQ_TABLE", "surveys")
table_ref = f"{bq_client.project}.{dataset_id}.{table_id}"


@app.post("/")
async def pubsub_push(request: Request):
    """Entry point for Pub/Sub push subscription"""
    envelope = await request.json()

    if "message" not in envelope:
        raise HTTPException(status_code=400, detail="No Pub/Sub message received")

    pubsub_message = envelope["message"]

    # Decode Pub/Sub message
    data = base64.b64decode(pubsub_message.get("data", "")).decode("utf-8")
    try:
        record = json.loads(data)
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Invalid JSON: {e}")

    # Prepare BigQuery row
    row = {
        "time": record["time"],
        "measurement": record["measurement"],
        "tags": json.dumps(record["tags"]),
        "fields": json.dumps(record["fields"]),
    }

    # Insert into BigQuery
    errors = bq_client.insert_rows_json(table_ref, [row])
    if errors:
        raise HTTPException(status_code=500, detail=f"BigQuery errors: {errors}")

    return {"status": "ok"}
