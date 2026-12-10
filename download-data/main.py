import hmac
import json
import logging
import os
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Set

from fastapi import FastAPI, Header, HTTPException, Query
from google.auth.exceptions import GoogleAuthError
from google.api_core.exceptions import GoogleAPIError
from google.cloud import bigquery

app = FastAPI()

_bq_client: Optional[bigquery.Client] = None
_BQ_IDENTIFIER_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def get_bq_client() -> bigquery.Client:
    """Return a lazily-created BigQuery client."""
    global _bq_client
    if _bq_client is None:
        project_id = os.environ.get("GCP_PROJECT") or os.environ.get(
            "GOOGLE_CLOUD_PROJECT"
        )
        _bq_client = bigquery.Client(project=project_id)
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


def load_api_key_allowlist() -> List[Dict[str, Any]]:
    """Load API keys and their allowed experiment IDs from service config."""
    raw_config = os.environ.get("DOWNLOAD_API_KEYS_JSON")
    if not raw_config:
        raise RuntimeError("DOWNLOAD_API_KEYS_JSON is not configured.")

    try:
        config = json.loads(raw_config)
    except json.JSONDecodeError as exc:
        raise RuntimeError("DOWNLOAD_API_KEYS_JSON must be valid JSON.") from exc

    keys = config.get("keys") if isinstance(config, dict) else None
    if not isinstance(keys, list):
        raise RuntimeError("DOWNLOAD_API_KEYS_JSON must contain a keys list.")

    seen_keys: Set[str] = set()
    normalized_keys: List[Dict[str, Any]] = []
    for index, entry in enumerate(keys):
        if not isinstance(entry, dict):
            raise RuntimeError(f"API key entry {index} must be an object.")

        api_key = entry.get("key")
        experiment_ids = entry.get("experiment_ids")
        if not isinstance(api_key, str) or not api_key:
            raise RuntimeError(f"API key entry {index} must include a non-empty key.")
        if api_key in seen_keys:
            raise RuntimeError("DOWNLOAD_API_KEYS_JSON contains duplicate keys.")
        if (
            not isinstance(experiment_ids, list)
            or not experiment_ids
            or not all(
                isinstance(experiment_id, str) and experiment_id
                for experiment_id in experiment_ids
            )
        ):
            raise RuntimeError(
                f"API key entry {index} must include non-empty experiment_ids."
            )

        seen_keys.add(api_key)
        normalized_keys.append(
            {
                "key": api_key,
                "experiment_ids": set(experiment_ids),
            }
        )

    return normalized_keys


def verify_api_key(x_api_key: Optional[str], experiment_id: str) -> None:
    if not x_api_key:
        raise HTTPException(status_code=401, detail="Invalid API key.")

    allowed_experiment_ids: Optional[Set[str]] = None
    for entry in load_api_key_allowlist():
        if hmac.compare_digest(x_api_key, entry["key"]):
            allowed_experiment_ids = entry["experiment_ids"]

    if allowed_experiment_ids is None:
        raise HTTPException(status_code=401, detail="Invalid API key.")
    # "*" in a key's experiment_ids lets that key (the study owner's) read every experiment.
    if "*" not in allowed_experiment_ids and experiment_id not in allowed_experiment_ids:
        raise HTTPException(
            status_code=403,
            detail="API key is not authorized for this experiment_id.",
        )


def build_query(
    table_ref: str,
    experiment_id: str,
    participant_id: Optional[str],
) -> str:
    filters = [
        "time >= @start_time",
        "time <= @end_time",
        "experiment_id = @experiment_id",
    ]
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
    experiment_id: str,
    participant_id: Optional[str],
) -> bigquery.QueryJobConfig:
    query_params: List[bigquery.ScalarQueryParameter] = [
        bigquery.ScalarQueryParameter("start_time", "TIMESTAMP", start_time),
        bigquery.ScalarQueryParameter("end_time", "TIMESTAMP", end_time),
        bigquery.ScalarQueryParameter("experiment_id", "STRING", experiment_id),
    ]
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
    if (
        not start_time
        or not end_time
        or not experiment_id
        or not experiment_id.strip()
    ):
        raise HTTPException(
            status_code=400,
            detail="start_time, end_time, and experiment_id are required.",
        )
    experiment_id = experiment_id.strip()

    parsed_start_time = parse_rfc3339_datetime(start_time, "start_time")
    parsed_end_time = parse_rfc3339_datetime(end_time, "end_time")
    if parsed_start_time > parsed_end_time:
        raise HTTPException(
            status_code=400,
            detail="start_time must be before or equal to end_time.",
        )

    try:
        verify_api_key(x_api_key, experiment_id)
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
    except GoogleAuthError as exc:
        logging.exception("Google authentication failed")
        raise HTTPException(
            status_code=500,
            detail=(
                "Google authentication is not configured. "
                "Set up Application Default Credentials locally or use a "
                "Cloud Run service account in deployment."
            ),
        ) from exc
    except RuntimeError as exc:
        logging.exception("Download service configuration error")
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    return {"count": len(rows), "data": rows}


@app.get("/health", status_code=200)
def health() -> Dict[str, str]:
    """Health check endpoint."""
    return {"status": "healthy"}
