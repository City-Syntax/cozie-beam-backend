# AGENTS.md

Instructions for coding agents (Claude Code, Codex, Cursor and others) working in this repository.
Human guides: [ONBOARDING.md](ONBOARDING.md) (running studies), [README.md](README.md), [deploy/README.md](deploy/README.md).

## What this is

Self-hosted Google Cloud backend for the Cozie Apple Watch survey app. It is live and collecting research data from
real participants.

- Project `citysyntax-research1`, region `asia-southeast1`. Always pass `--project=citysyntax-research1` to `gcloud`
  and `--project_id=citysyntax-research1` to `bq`; the user's default project may be different.
- Flow: app → `cozie-ingest` → Pub/Sub `survey-ingest` → `cozie-process` → BigQuery `survey_data.surveys`.
  `cozie-app-read` serves the app's Data tab and survey files; `cozie-download` serves researchers.
- Python services: `ingest-data/`, `process-data/`, `app-read/`, `download-data/` (FastAPI, one `main.py` each).
- Scripts: `deploy/deploy.sh`, `deploy/fetch_keys.py`, `deploy/make_keys.py`, `deploy/make_setup_links.py`,
  `query_data.py`.

## Hard rules

1. **Do not print, log, commit or send** the contents of `local/` (`keys.json`, `participants.csv`, `setup/`,
   `study.json`). Refer to keys by name only.
2. **Do not change the live API keys.** Never run `deploy.sh` with `ROTATE_KEYS=1` or `make_keys.py --force` unless
   the user explicitly asks and understands that every participant's QR code stops working.
3. **Do not delete or overwrite study data**: no `bq rm`, `DELETE`/`TRUNCATE`/`CREATE OR REPLACE` on
   `survey_data`, no deleting Pub/Sub subscriptions or Cloud Run services, without the user's explicit request.
   Queries for analysis are read-only `SELECT`s.
4. **Do not change IAM** (who has access, service account roles) unless asked.
5. **Ask before deploying.** `bash deploy/deploy.sh services` changes the live services participants use.
6. Run the tests before any deploy and report the result.

## Commands

```bash
pip install fastapi httpx pydantic pytest tzdata
python -m pytest tests                     # offline; Google clients are faked; must pass

python deploy/fetch_keys.py                # local/keys.json from Secret Manager (if missing)
bash deploy/deploy.sh services             # redeploy the four services (ask first)

python query_data.py --experiment ID --surveys --limit 0 --csv out.csv   # read data
```

On Windows, run `.sh` scripts in Git Bash. If `bq` hangs or `gcloud` shows certificate errors, HTTPS is being
intercepted: set `CLOUDSDK_CORE_CUSTOM_CA_CERTS_FILE` to a `.pem` of the system's trusted roots.

## Data model

One BigQuery row per record: `time`, `experiment_id`, `participant_id`, `tags` (JSON text), `fields` (JSON text),
`received_at`, `time_raw`. Read values with `JSON_VALUE(fields, '$.name')`.

- Watch surveys: rows where `JSON_VALUE(fields, '$.ws_survey_count') IS NOT NULL`. Answers are keyed by question ID
  from the survey file (e.g. `q_thermal`, values like "Cooler", "No Change", "Warmer").
- HealthKit: `ts_…` fields. Device and app info: `si_…`. Location with a survey: `ws_latitude`, `ws_longitude`.
- `time` is UTC in BigQuery; convert with `DATETIME(time, 'Asia/Singapore')`.
- Filter by `experiment_id` and a `time` range: the table is partitioned by day on `time` and clustered by
  `experiment_id`, `participant_id`.
- `experiment_id = 'smoke_test'` rows are test data.

## Changing code

- Keep the app's contract: the app POSTs `{time, measurement, tags, fields}` (or a list) with `x-api-key`, and its
  Data tab expects a list of `{label, data}` strings from `GET /`. The app itself cannot be changed from here.
- Watch survey files in `app-read/surveys/` must be strict JSON. Their titles in setup links must not be a built-in
  Cozie name ("Thermal (short)" etc.), or the app loads the Cozie team's copy instead.
- Schema changes: only add `NULLABLE` columns to `storage/schema.json`, then `bq update`. Never remove or rename.
- Add or update tests in `tests/test_services.py` for any service change.
- Update the relevant README when behaviour or commands change.
