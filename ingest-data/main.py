import os
import json
from typing import List, Union
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field
from google.cloud import pubsub_v1


# --------- Pydantic models for validation ---------
class Tags(BaseModel):
    id_onesignal: str
    id_participant: str
    id_password: str


class Fields(BaseModel):
    ws_survey_count: int
    ws_timestamp_start: str
    ws_timestamp_location: str
    ws_longitude: float
    ws_latitude: float
    ws_altitude: float
    ws_location_floor: int
    ws_location_accuracy_horizontal: float
    ws_location_accuracy_vertical: float
    ws_location_acquisition_method: str
    ws_location_source_device: str
    q_preference_thermal: str
    q_preference_noise: str
    q_noise_source: str
    q_headphones: str
    q_preference: str
    transmit_trigger: str


class Payload(BaseModel):
    time: str
    measurement: str
    tags: Tags
    fields: Fields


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


@app.get("/health")
def health():
    return {"status": "healthy"}
