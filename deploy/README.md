# Running our own Cozie backend

This copy of `cozie-app/cozie-apple-google-backend` runs on Google Cloud project
`citysyntax-research1`, region `asia-southeast1` (Singapore). Participants use the
normal Cozie app from the App Store; a setup link points the app at these services.

```
iPhone / Watch ──POST──▶ cozie-ingest ──▶ Pub/Sub survey-ingest ──push──▶ cozie-process ──▶ BigQuery survey_data.surveys
       │                                         └─ after 10 failed tries ─▶ survey-ingest-dead (kept 7 days)
       └──GET───▶ cozie-app-read  (Data tab counts; also serves /surveys/*.json)
researcher ─GET─▶ cozie-download  (/download, researcher key)
```

## Changes from upstream

| Where | Change | Why |
|---|---|---|
| ingest-data | Checks the `x-api-key` the app sends (`INGEST_API_KEYS`) | Upstream accepted uploads from anyone with the URL |
| ingest-data | Accepts `/` and `/ingest`; empty body → 200; `id_onesignal` optional; extra tags kept | Matches what the app actually sends |
| process-data | Reads several time formats; unreadable time → receive time, original kept in `time_raw` | Upstream crashed on any other format, and Pub/Sub retried forever |
| process-data | Malformed records are logged and acknowledged; BigQuery failures retry, then go to a dead-letter topic | No endless retry loops |
| process-data | insertId from the Pub/Sub message id; `received_at` column | Fewer duplicates; shows upload delay |
| app-read (new) | The read endpoint the app's Data tab calls | Upstream had none |
| app-read (new) | Serves watch-survey files at `/surveys/<name>.json` | No dependency on anyone's GitHub |
| download-data | `"*"` in a key's `experiment_ids` allows every experiment | Owner key |
| storage | Table clustered by experiment_id, participant_id | Cheaper per-participant reads |
| Dockerfiles | Health check uses Python, not curl | curl is not in the slim image |

## Files that are not in git

`local/` is git-ignored. It holds:

- `keys.json`: the app's write and read keys and the researcher download key. On a new machine get the live ones with
  `python deploy/fetch_keys.py`; `python deploy/make_keys.py` is only for setting up a brand-new project.
  The same keys are in Secret Manager (`cozie-ingest-keys`, `cozie-read-keys`, `cozie-download-keys`).
- `study.json`: the study settings for setup links (copy of `deploy/study.example.json`).
- `setup/`: generated participant links and QR sheet.

## Deploy or update

From bash (Git Bash on Windows), signed in to gcloud as a project owner:

```bash
# Only if HTTPS is intercepted on your machine (antivirus/proxy): point gcloud and bq at your trusted roots
# export CLOUDSDK_CORE_CUSTOM_CA_CERTS_FILE=/path/to/roots.pem
bash deploy/deploy.sh            # everything (safe to re-run)
bash deploy/deploy.sh services   # code changes only
```

Run the offline tests first: `pip install fastapi httpx pydantic pytest tzdata` then `pytest tests`.

## Setting up participants

1. Edit `local/study.json`: `experiment_id`, number of participants, survey file and title, reminder times.
   The survey title must not be one of Cozie's built-in names ("Thermal (short)" and so on), or the app fetches
   the Cozie team's copy instead of ours.
2. `python deploy/make_setup_links.py local/study.json` (install `qrcode` for QR codes).
3. Each participant installs Cozie from the App Store, then scans their own QR code from `local/setup/index.html`
   with the iPhone camera (or opens their link on the phone). Passwords are kept in `participants.csv`, so re-running
   does not change anyone's credentials.

To use your own survey, add its JSON to `app-read/surveys/`, run `bash deploy/deploy.sh services`, and set
`watch_survey` in `study.json` to the file name.

## Getting the data

- BigQuery console: dataset `survey_data`, table `surveys`. `tags` and `fields` are JSON strings:
  `SELECT time, participant_id, JSON_VALUE(fields, '$.q_thermal_preference') FROM survey_data.surveys WHERE experiment_id = 'pilot'`
- Download API: `curl -H "X-API-Key: <download key>" "<cozie-download URL>/download?experiment_id=pilot&start_time=2026-12-01T00:00:00Z&end_time=2026-12-31T23:59:59Z"`

## What it still depends on

- The Cozie app on the App Store (the Cozie team's Apple account).
- On-demand push notifications go through the Cozie team's OneSignal account. Scheduled reminders do not; the phone
  schedules them itself.

## Cost controls

Every service scales to zero and is capped at 5 instances. Reads for one participant are capped at 2 GB billed.
Expect a few dollars a month at most for tens of participants.
