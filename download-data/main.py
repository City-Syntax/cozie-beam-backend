import hmac
import json
import logging
import os
import re
from datetime import datetime
from typing import Any, Dict, List, Optional

from fastapi import FastAPI, Header, HTTPException, Query
from google.api_core.exceptions import GoogleAPIError
from google.cloud import bigquery

app = FastAPI()

_bq_client: Optional[bigquery.Client] = None
_BQ_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def get_bq_client() -> bigquery.Client:
    """Return a lazily-created BigQuery client."""
    global _bq_client
    if _bq_client is None:
        _bq_client = bigquery.Client()
    return _bq_client


def parse_rfc3339_datetime(value: str, param_name: str) -> datetime:
    """Parse an RFC3339/ISO datetime and require an explicit timezone."""
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = f"{normalized[:-1]}+00:00"

    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        for fmt in ("%Y-%m-%dT%H:%M:%S.%f%z", "%Y-%m-%dT%H:%M:%S%z"):
            try:
                parsed = datetime.strptime(normalized, fmt)
                break
            except ValueError:
                continue
        else:
            raise HTTPException(
                status_code=400,
                detail=f"{param_name} must be an RFC3339 datetime.",
            )

    if parsed.tzinfo is None:
        raise HTTPException(
            status_code=400,
            detail=f"{param_name} must include a timezone offset.",
        )

    return parsed


def parse_json_column(value: Any) -> Any:
    """Parse JSON string columns, preserving raw values when invalid."""
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            logging.debug("Could not parse JSON column value: %s", value)
    return value


def validate_bq_identifier(value: str, env_name: str) -> str:
    if not _BQ_IDENTIFIER_RE.match(value):
        raise RuntimeError(f"{env_name} must be a valid BigQuery identifier.")
    return value


def get_table_ref(client: bigquery.Client) -> str:
    dataset_id = validate_bq_identifier(
        os.environ.get("BQ_DATASET", "survey_data"),
        "BQ_DATASET",
    )
    table_id = validate_bq_identifier(
        os.environ.get("BQ_TABLE", "surveys"),
        "BQ_TABLE",
    )
    return f"`{client.project}.{dataset_id}.{table_id}`"


def verify_api_key(x_api_key: Optional[str]) -> None:
    expected_api_key = os.environ.get("DOWNLOAD_API_KEY")
    if not expected_api_key:
        raise HTTPException(status_code=500, detail="DOWNLOAD_API_KEY is not configured.")

    if not x_api_key or not hmac.compare_digest(x_api_key, expected_api_key):
        raise HTTPException(status_code=401, detail="Invalid API key.")


def build_query(
    table_ref: str,
    experiment_id: Optional[str],
    participant_id: Optional[str],
) -> str:
    filters = ["time >= @start_time", "time <= @end_time"]
    if experiment_id:
        filters.append("experiment_id = @experiment_id")
    if participant_id:
        filters.append("participant_id = @participant_id")

    where_clause = " AND ".join(filters)
    return f"""
        SELECT time, experiment_id, participant_id, tags, fields
        FROM {table_ref}
        WHERE {where_clause}
        ORDER BY time ASC
    """


def build_query_config(
    start_time: datetime,
    end_time: datetime,
    experiment_id: Optional[str],
    participant_id: Optional[str],
) -> bigquery.QueryJobConfig:
    query_params: List[bigquery.ScalarQueryParameter] = [
        bigquery.ScalarQueryParameter("start_time", "TIMESTAMP", start_time),
        bigquery.ScalarQueryParameter("end_time", "TIMESTAMP", end_time),
    ]
    if experiment_id:
        query_params.append(
            bigquery.ScalarQueryParameter("experiment_id", "STRING", experiment_id)
        )
    if participant_id:
        query_params.append(
            bigquery.ScalarQueryParameter("participant_id", "STRING", participant_id)
        )

    return bigquery.QueryJobConfig(query_parameters=query_params)


def serialize_row(row: Any) -> Dict[str, Any]:
    row_dict = dict(row.items())
    time_value = row_dict.get("time")
    if isinstance(time_value, datetime):
        row_dict["time"] = time_value.isoformat()
    row_dict["tags"] = parse_json_column(row_dict.get("tags"))
    row_dict["fields"] = parse_json_column(row_dict.get("fields"))
    return row_dict


@app.get("/download")
def download_data(
    start_time: Optional[str] = Query(default=None),
    end_time: Optional[str] = Query(default=None),
    experiment_id: Optional[str] = Query(default=None),
    participant_id: Optional[str] = Query(default=None),
    x_api_key: Optional[str] = Header(default=None, alias="X-API-Key"),
) -> Dict[str, Any]:
    """Download survey data from BigQuery for an inclusive time range."""
    verify_api_key(x_api_key)

    if not start_time or not end_time:
        raise HTTPException(status_code=400, detail="start_time and end_time are required.")

    parsed_start_time = parse_rfc3339_datetime(start_time, "start_time")
    parsed_end_time = parse_rfc3339_datetime(end_time, "end_time")
    if parsed_start_time > parsed_end_time:
        raise HTTPException(
            status_code=400,
            detail="start_time must be before or equal to end_time.",
        )

    try:
        client = get_bq_client()
        query = build_query(get_table_ref(client), experiment_id, participant_id)
        job_config = build_query_config(
            parsed_start_time,
            parsed_end_time,
            experiment_id,
            participant_id,
        )
        rows = [
            serialize_row(row)
            for row in client.query(query, job_config=job_config).result()
        ]
    except GoogleAPIError as exc:
        logging.exception("BigQuery query failed")
        raise HTTPException(status_code=500, detail=f"BigQuery error: {exc}") from exc
    except RuntimeError as exc:
        logging.exception("Download service configuration error")
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {"count": len(rows), "data": rows}


@app.get("/health", status_code=200)
def health() -> Dict[str, str]:
    """Health check endpoint."""
    return {"status": "healthy"}
