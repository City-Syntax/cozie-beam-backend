"""Print or export Cozie rows from BigQuery.

    python query_data.py --experiment pilot                      # latest 20 rows
    python query_data.py --experiment pilot --surveys --limit 0  # all watch surveys
    python query_data.py --experiment pilot --participant P01 --csv p01.csv

Needs ``pip install google-cloud-bigquery`` and Google credentials with BigQuery read access
(``gcloud auth application-default login``). ``run_query`` can also be imported and used
with your own SQL; ``tags`` and ``fields`` come back as dicts.
"""

import argparse
import csv
import json
import logging
import os
import sys
from typing import Any, Dict, List, Optional

from google.api_core.exceptions import GoogleAPIError
from google.cloud import bigquery

logging.basicConfig(level=logging.INFO)

DEFAULT_PROJECT = "citysyntax-research1"


def run_query(
    query: str,
    project: Optional[str] = None,
    params: Optional[List[bigquery.ScalarQueryParameter]] = None,
) -> List[Dict[str, Any]]:
    """Run a BigQuery SQL query and return rows as dicts, with JSON columns parsed."""
    project = project or os.environ.get("GOOGLE_CLOUD_PROJECT") or DEFAULT_PROJECT
    client = bigquery.Client(project=project)
    try:
        job = client.query(query, job_config=bigquery.QueryJobConfig(query_parameters=params or []))
        result = job.result()
    except GoogleAPIError as exc:
        raise RuntimeError(f"BigQuery error: {exc}") from exc

    rows: List[Dict[str, Any]] = []
    for row in result:
        row_dict = dict(row.items())
        for key in ("tags", "fields"):
            val = row_dict.get(key)
            if isinstance(val, str):
                try:
                    row_dict[key] = json.loads(val)
                except json.JSONDecodeError:
                    logging.debug("Could not parse %s as JSON: %s", key, val)
        rows.append(row_dict)
    return rows


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--experiment", required=True, help="experiment_id")
    ap.add_argument("--participant", help="only this participant_id")
    ap.add_argument("--surveys", action="store_true", help="only watch survey records")
    ap.add_argument("--limit", type=int, default=20, help="rows to return, newest first (0 = all)")
    ap.add_argument("--project", default=os.environ.get("GOOGLE_CLOUD_PROJECT", DEFAULT_PROJECT))
    ap.add_argument("--table", default="survey_data.surveys", help="dataset.table")
    ap.add_argument("--csv", help="write to this CSV file instead of printing")
    args = ap.parse_args()

    where = ["experiment_id = @experiment"]
    params = [bigquery.ScalarQueryParameter("experiment", "STRING", args.experiment)]
    if args.participant:
        where.append("participant_id = @participant")
        params.append(bigquery.ScalarQueryParameter("participant", "STRING", args.participant))
    if args.surveys:
        where.append("JSON_VALUE(fields, '$.ws_survey_count') IS NOT NULL")
    limit = f"LIMIT {args.limit}" if args.limit > 0 else ""
    sql = f"""
        SELECT time, received_at, experiment_id, participant_id, tags, fields
        FROM `{args.project}.{args.table}`
        WHERE {' AND '.join(where)}
        ORDER BY time DESC
        {limit}
    """
    try:
        rows = run_query(sql, project=args.project, params=params)
    except RuntimeError as e:
        sys.exit(str(e))

    if not args.csv:
        for r in rows:
            print(r["time"], r["participant_id"], json.dumps(r["fields"], ensure_ascii=False))
        print(f"{len(rows)} rows", file=sys.stderr)
        return

    # One column per field name, so the CSV opens straight into a spreadsheet.
    field_names = sorted({k for r in rows for k in (r["fields"] or {})})
    with open(args.csv, "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(["time", "received_at", "experiment_id", "participant_id", *field_names])
        for r in rows:
            fields = r["fields"] or {}
            w.writerow([r["time"], r["received_at"], r["experiment_id"], r["participant_id"],
                        *[fields.get(k, "") for k in field_names]])
    print(f"{len(rows)} rows -> {args.csv}", file=sys.stderr)


if __name__ == "__main__":
    main()
