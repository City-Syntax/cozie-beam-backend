"""App read service: the counts shown at the top of the Cozie app's Data tab.

The Cozie iPhone app calls its read URL with GET and the read key in the
``x-api-key`` header, passing ``id_participant``, ``id_experiment`` and
``id_password`` as query parameters.

- Without ``request`` (what current app versions send) it expects a list of
  ``{"label": ..., "data": ...}`` rows, shown as-is.
- With ``request`` (older versions) it expects an object with the requested keys
  out of ``ws_survey_count_valid``, ``ws_survey_count_invalid`` and
  ``ws_timestamp_survey_last`` (UTC, ``dd.MM.yyyy - HH:mm``), all strings.

Only rows whose stored ``id_password`` matches are counted, so knowing a
participant ID alone does not reveal anything.

It also serves the watch-survey definitions in ``surveys/`` at
``/surveys/<name>.json`` (public: questions only).

Environment:
    READ_API_KEYS  comma-separated keys the app may send (required)
    BQ_DATASET     dataset name (default ``survey_data``)
    BQ_TABLE       table name (default ``surveys``)
    DISPLAY_TZ     time zone for the list view (default ``Asia/Singapore``)
    LOOKBACK_DAYS  how far back to count (default 730)
"""

import hmac
import logging
import os
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional
from zoneinfo import ZoneInfo

from fastapi import FastAPI, Header, HTTPException, Query
from fastapi.responses import Response
from google.cloud import bigquery

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("app-read")

app = FastAPI()

IDENT = re.compile(r"^[A-Za-z0-9_-]+$")
SURVEY_NAME = re.compile(r"^[A-Za-z0-9_-]+\.json$")
SURVEY_DIR = Path(__file__).resolve().parent / "surveys"

_client: Optional[bigquery.Client] = None


def client() -> bigquery.Client:
    global _client
    if _client is None:
        _client = bigquery.Client()
    return _client


def table_ref() -> str:
    dataset = os.environ.get("BQ_DATASET", "survey_data")
    table = os.environ.get("BQ_TABLE", "surveys")
    for name in (dataset, table):
        if not IDENT.match(name):
            raise RuntimeError("BQ_DATASET / BQ_TABLE must be plain identifiers")
    return f"`{client().project}.{dataset}.{table}`"


def check_key(x_api_key: Optional[str]) -> None:
    keys = [k.strip() for k in os.environ.get("READ_API_KEYS", "").split(",") if k.strip()]
    if not keys:
        log.error("READ_API_KEYS is not configured")
        raise HTTPException(status_code=503, detail="Service not configured.")
    if not x_api_key or not any(hmac.compare_digest(x_api_key, k) for k in keys):
        raise HTTPException(status_code=401, detail="Invalid API key.")


def summary(experiment: str, participant: str, password: str) -> Dict[str, Any]:
    days = int(os.environ.get("LOOKBACK_DAYS", "730"))
    sql = f"""
        WITH r AS (
          SELECT
            time,
            received_at,
            JSON_VALUE(fields, '$.ws_survey_count') IS NOT NULL AS is_ws,
            COALESCE(JSON_VALUE(fields, '$.ws_timestamp_start'), CAST(time AS STRING)) AS ws_start
          FROM {table_ref()}
          WHERE experiment_id = @experiment
            AND participant_id = @participant
            AND JSON_VALUE(tags, '$.id_password') = @password
            AND time >= TIMESTAMP_SUB(CURRENT_TIMESTAMP(), INTERVAL @days DAY)
        )
        SELECT
          COUNTIF(is_ws) AS n_ws,
          COUNT(DISTINCT IF(is_ws, ws_start, NULL)) AS n_ws_distinct,
          MAX(IF(is_ws, time, NULL)) AS last_ws,
          MAX(COALESCE(received_at, time)) AS last_upload
        FROM r
    """
    job = client().query(
        sql,
        job_config=bigquery.QueryJobConfig(
            query_parameters=[
                bigquery.ScalarQueryParameter("experiment", "STRING", experiment),
                bigquery.ScalarQueryParameter("participant", "STRING", participant),
                bigquery.ScalarQueryParameter("password", "STRING", password),
                bigquery.ScalarQueryParameter("days", "INT64", days),
            ],
            # A read for one participant should be tiny; refuse anything runaway.
            maximum_bytes_billed=2 * 1024**3,
        ),
    )
    row = next(iter(job.result()), None)
    if row is None:
        return {"valid": 0, "invalid": 0, "last_ws": None, "last_upload": None}
    n_ws = row["n_ws"] or 0
    distinct = row["n_ws_distinct"] or 0
    # A survey sent twice (same start time) counts once; the repeats are "invalid".
    return {
        "valid": distinct,
        "invalid": n_ws - distinct,
        "last_ws": row["last_ws"],
        "last_upload": row["last_upload"],
    }


def fmt(dt: Optional[datetime], tz) -> str:
    if dt is None:
        return "-"
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(tz).strftime("%d.%m.%Y - %H:%M")


@app.get("/")
def read(
    id_participant: str = Query(default=""),
    id_experiment: str = Query(default=""),
    id_password: str = Query(default=""),
    request: Optional[str] = Query(default=None),
    x_api_key: Optional[str] = Header(default=None),
) -> Any:
    check_key(x_api_key)
    if not id_participant or not id_experiment:
        raise HTTPException(status_code=400, detail="id_participant and id_experiment are required.")

    try:
        s = summary(id_experiment, id_participant, id_password)
    except Exception:  # noqa: BLE001
        log.exception("Summary query failed")
        raise HTTPException(status_code=500, detail="Could not read data.")

    if request is not None:
        body = {
            "ws_survey_count_valid": str(s["valid"]),
            "ws_survey_count_invalid": str(s["invalid"]),
            "ws_timestamp_survey_last": fmt(s["last_ws"], timezone.utc),
        }
        return {k: v for k, v in body.items() if k in request} or body

    tz = ZoneInfo(os.environ.get("DISPLAY_TZ", "Asia/Singapore"))
    rows: List[Dict[str, str]] = [
        {"label": "Valid Survey Count", "data": str(s["valid"])},
        {"label": "Invalid Survey Count", "data": str(s["invalid"])},
        {"label": "Last Watch Survey", "data": fmt(s["last_ws"], tz)},
        {"label": "Last Data Received", "data": fmt(s["last_upload"], tz)},
    ]
    return rows


@app.get("/surveys/{name}")
def survey_file(name: str) -> Response:
    """Serve a watch-survey definition bundled with this service (surveys/*.json).

    The app downloads the survey from the ``api_watch_survey_url`` in its setup
    link; serving it here means the study does not depend on anyone's GitHub.
    """
    path = SURVEY_DIR / name
    if not SURVEY_NAME.match(name) or not path.is_file():
        raise HTTPException(status_code=404, detail="No such survey.")
    return Response(path.read_bytes(), media_type="application/json",
                    headers={"Cache-Control": "public, max-age=300"})


@app.get("/health", status_code=200)
def health() -> dict:
    return {"status": "healthy"}
