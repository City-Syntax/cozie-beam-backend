# Onboarding: running studies on cozie-beam-backend

For a team member taking over day-to-day running and maintenance. Full reference: [README.md](README.md) and
[deploy/README.md](deploy/README.md).

## Facts

| Item | Value |
|---|---|
| What it is | Our backend for the Cozie Apple Watch survey app. Participants use the App Store app; a QR code points it at us. |
| Google Cloud project | `citysyntax-research1` ([Console](https://console.cloud.google.com/?project=citysyntax-research1)) |
| Region | `asia-southeast1` (Singapore). All data stays here. |
| Data | BigQuery dataset `survey_data`, table `surveys`, one row per record |
| Services (Cloud Run) | `cozie-ingest` (uploads), `cozie-process` (writes to BigQuery), `cozie-app-read` (app Data tab, survey files), `cozie-download` (researcher downloads) |
| Keys | Secret Manager: `cozie-ingest-keys`, `cozie-read-keys`, `cozie-download-keys`; local copy in `local/keys.json` |
| Code | https://github.com/City-Syntax/cozie-beam-backend |

## 1. One-time setup

Install the [Google Cloud CLI](https://cloud.google.com/sdk/docs/install), Python 3.10+ and Git. On Windows, run the
commands in **Git Bash**.

```bash
gcloud auth login                          # your Google account with access to the project
gcloud auth application-default login      # lets Python scripts use the same account
gcloud config set project citysyntax-research1

git clone https://github.com/City-Syntax/cozie-beam-backend.git
cd cozie-beam-backend
pip install qrcode google-cloud-bigquery
python deploy/fetch_keys.py                # writes local/keys.json
```

`local/` is git-ignored. Never commit, share or post anything in it.

## 2. Set up a study

```bash
cp deploy/study.example.json local/study.json
```

Edit `local/study.json`:

| Field | Set to |
|---|---|
| `experiment_id` | New name per study or pilot, e.g. `office-2027-01` |
| `participant_count` | Number of participants (IDs become P01, P02…) |
| `watch_survey` | Survey file in `app-read/surveys/` |
| `watch_survey_title` | Any title **except** Cozie's built-in names ("Thermal (short)", "Thermal (long)", "Demo", "Noise and privacy", "Movement", "Privacy", "Infection Risk") |
| `wss_participation_days`, `_time_start`, `_time_end`, `wss_reminder_interval` | When and how often the watch reminds them |

All settings: [README → Study settings](README.md#study-settings-localstudyjson).

```bash
python deploy/make_setup_links.py local/study.json
```

Open `local/setup/index.html`: one QR code per participant. Keep `local/setup/participants.csv`: it holds the
participant passwords, and re-running reuses them so existing QR codes keep working.

## 3. Each participant

1. Install **Cozie** from the App Store (iPhone paired with an Apple Watch).
2. **Before using the app**, scan **their own** QR code with the iPhone camera, then tap *Open in Cozie*.
   Data sent before scanning goes to the Cozie team's server, not ours.
3. Check:
   - App → **Advanced** tab: *API Write URL* starts with `https://cozie-ingest-`.
   - After one watch survey, App → **Data** tab: *Valid Survey Count* is 1.

## 4. Get the data

```bash
python query_data.py --experiment EXPERIMENT_ID --surveys --limit 0 --csv data.csv   # watch surveys
python query_data.py --experiment EXPERIMENT_ID --limit 0 --csv all.csv              # everything
```

Or BigQuery console → `survey_data.surveys`. Survey answers are in `fields`, keyed by question ID
(e.g. `JSON_VALUE(fields, '$.q_thermal')`). Example queries: [storage/README.md](storage/README.md).

## 5. Check it is healthy

| Check | How |
|---|---|
| Data arriving | `python query_data.py --experiment EXPERIMENT_ID --limit 5` shows recent rows |
| Errors | Console → Cloud Run → a service → Logs |
| Failed records | `gcloud pubsub subscriptions pull survey-ingest-dead-hold --limit 10` should return nothing |
| Cost | Console → Billing. Expect a few US dollars a month at most. |

## 6. Change the backend (only when needed)

```bash
pip install fastapi httpx pydantic pytest tzdata
python -m pytest tests                 # must pass before deploying
bash deploy/deploy.sh services         # rebuild and redeploy the four services (about 10 minutes)
```

New survey: add its JSON to `app-read/surveys/`, deploy as above, set `watch_survey` in `local/study.json`.

## Rules

- **Never** run `deploy.sh` with `ROTATE_KEYS=1`, or `make_keys.py`: replacing the live keys breaks every
  participant's QR code.
- **Never** delete anything in the Google Cloud project: it holds the study data.
- **Never** commit `local/` or paste keys into chat, email or issues.
- Use a new `experiment_id` per study. Use `smoke_test` for tests so they are easy to leave out.
- Get the previous `participants.csv` before regenerating links for a study someone else set up.

## If something fails

| Problem | Fix |
|---|---|
| `fetch_keys.py`: permission denied | Signed in with the wrong account: `gcloud auth login` again |
| `query_data.py`: "default credentials were not found" | `gcloud auth application-default login` |
| `deploy.sh`: "differs from the live secret" | `python deploy/fetch_keys.py --force`, then run again |
| App shows the wrong survey | `watch_survey_title` matches a built-in Cozie name; change it and make new links |
| Data tab empty after a survey | Check the Advanced tab URLs; the participant may have used the app before scanning, so rescan |
| Anything else | [deploy/README.md → Troubleshooting](deploy/README.md#troubleshooting), then ask |
