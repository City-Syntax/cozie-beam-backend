# python
import os
import json
import logging
from typing import Any, Dict, List, Optional

from google.cloud import bigquery
from google.api_core.exceptions import GoogleAPIError

logging.basicConfig(level=logging.INFO)


def run_query(query: str, project: Optional[str] = None) -> List[Dict[str, Any]]:
    """Run a BigQuery SQL query and return rows as list of dicts.

    Parameters
    ----------
    query
        The SQL query to execute.
    project
        Optional GCP project id. If not provided, the client will
        attempt to read it from the environment variable
        `GOOGLE_CLOUD_PROJECT`.

    Returns
    -------
    list of dict
        Query results. If columns `tags` or `fields` are JSON strings,
        they are parsed into Python objects.

    Raises
    ------
    RuntimeError
        On client/project configuration or BigQuery errors.
    """
    project = project or os.environ.get("GOOGLE_CLOUD_PROJECT")
    if not project:
        raise RuntimeError(
            "Project not provided. Set `project` or export "
            "`GOOGLE_CLOUD_PROJECT` environment variable."
        )

    client = bigquery.Client(project=project)

    try:
        job = client.query(query)
        result = job.result()
    except GoogleAPIError as exc:
        logging.error("BigQuery query failed: %s", exc)
        raise RuntimeError(f"BigQuery error: {exc}") from exc

    rows: List[Dict[str, Any]] = []
    for row in result:
        row_dict = dict(row.items())
        # parse JSON columns if stored as strings
        for key in ("tags", "fields"):
            val = row_dict.get(key)
            if isinstance(val, str):
                try:
                    row_dict[key] = json.loads(val)
                except json.JSONDecodeError:
                    # leave as string if not valid JSON
                    logging.debug("Could not parse %s as JSON: %s", key, val)
        rows.append(row_dict)

    return rows


# Usage example
if __name__ == "__main__":
    # Option 1: set environment variable on macOS terminal
    # export GOOGLE_CLOUD_PROJECT=cozie-471007

    # Option 2: run gcloud config set project
    # gcloud config set project cozie-471007
    #
    # Option 2: pass project explicitly to run_query(...)
    sample_query = """
        SELECT time, experiment_id, participant_id, fields
        FROM `cozie-471007.survey_data.surveys`
        WHERE participant_id = 'Participant_F1'
        ORDER BY time DESC
        LIMIT 10
    """
    try:
        results = run_query(sample_query, project="cozie-471007")
        for r in results:
            print(r)
    except RuntimeError as e:
        logging.error("Failed to fetch data: %s", e)
