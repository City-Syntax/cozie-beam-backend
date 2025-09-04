import os
import json
from typing import List, Union
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from google.cloud import pubsub_v1


# --------- Pydantic models for validation ---------
class Tags(BaseModel):
    id_onesignal: str
    id_participant: str
    id_password: str


class Payload(BaseModel):
    time: str
    measurement: str
    tags: Tags
    fields: dict


# --------- FastAPI setup ---------
app = FastAPI()

# Pub/Sub client
project_id = os.environ.get("GCP_PROJECT", "cozie-471007")
topic_id = os.environ.get("PUBSUB_TOPIC", "survey-ingest")
publisher = pubsub_v1.PublisherClient()
topic_path = publisher.topic_path(project_id, topic_id)


# --------- Routes ---------
@app.post("/ingest")
async def ingest(data: Union[Payload, List[Payload]]):
    try:
        records = data if isinstance(data, list) else [data]

        # Batch publish
        futures = []
        for record in records:
            message = json.dumps(record.dict()).encode("utf-8")
            futures.append(publisher.publish(topic_path, message))

        # Ensure all publishes succeed
        for f in futures:
            f.result()

        return {"status": "ok", "count": len(records)}

    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health", status_code=200)
def health():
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
