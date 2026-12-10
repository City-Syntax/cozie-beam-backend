# cozie-beam-backend

Our own backend for the [Cozie](https://cozie-apple.app) Apple Watch survey app. Participants install the normal
Cozie app from the App Store and scan a setup QR code; from then on their survey answers and health data go to
**our** Google Cloud project (`citysyntax-research1`, Singapore region), not to the Cozie team's servers.

Based on [cozie-app/cozie-apple-google-backend](https://github.com/cozie-app/cozie-apple-google-backend) (MIT),
with fixes and an extra service. See [deploy/README.md](deploy/README.md) for what changed and how it fits together.

## What you need

- A Google account with access to project `citysyntax-research1`. Ask the project owner for:
  - **Running a study** (setup links, data): Secret Manager Secret Accessor, Cloud Run Viewer,
    BigQuery Data Viewer and BigQuery Job User.
  - **Redeploying** the services: Owner (or Editor plus Service Account User and Security Admin).
- [Google Cloud CLI](https://cloud.google.com/sdk/docs/install) (`gcloud` and `bq`), signed in:
  `gcloud auth login` and `gcloud auth application-default login`.
- Python 3.10+ and bash (macOS/Linux terminal, or Git Bash on Windows).

## Quick start

```bash
git clone https://github.com/City-Syntax/cozie-beam-backend.git
cd cozie-beam-backend
pip install qrcode                      # optional, for QR codes on the setup sheet

python deploy/fetch_keys.py             # copies the live API keys into local/keys.json (git-ignored)
cp deploy/study.example.json local/study.json
# edit local/study.json: experiment_id, participants, survey, reminder times
python deploy/make_setup_links.py local/study.json
```

Open `local/setup/index.html`. Each participant installs **Cozie** from the App Store on an iPhone paired with an
Apple Watch, then scans **their own** QR code with the iPhone camera. After their first watch survey, the app's Data
tab shows "Valid Survey Count 1".

## Study settings (`local/study.json`)

| Setting | Meaning |
|---|---|
| `experiment_id` | Name of the study; every row in BigQuery carries it. Use a new one per study or pilot. |
| `participant_count` + `participant_prefix`, or `participants` | Makes IDs P01, P02… or uses your list. |
| `watch_survey` | A file in `app-read/surveys/`, or a full URL to a survey JSON. |
| `watch_survey_title` | Shown in the app. **Must not** be a built-in Cozie name ("Thermal (short)", "Thermal (long)", "Demo", "Noise and privacy", "Movement", "Privacy", "Infection Risk"), or the app loads the Cozie team's copy instead. |
| `wss_*` | Watch survey goal, reminder interval (minutes), days (`Mo,Tu,We,Th,Fr`), start/end time. |
| `pss_*`, `phone_survey_url` | Optional phone survey reminder and link. |

Participant passwords are stored in `local/setup/participants.csv` and reused when you re-run, so links stay the
same. That file exists only on the machine that made the links: if a teammate made the links for an experiment,
get their `participants.csv` before regenerating, or the new links will carry new passwords.

## Getting the data

BigQuery console → project `citysyntax-research1` → dataset `survey_data` → table `surveys`. One row per upload
record; `tags` and `fields` are JSON text:

```sql
SELECT time, participant_id,
       JSON_VALUE(fields, '$.q_thermal_preference') AS thermal_preference
FROM survey_data.surveys
WHERE experiment_id = 'pilot' AND JSON_VALUE(fields, '$.ws_survey_count') IS NOT NULL
ORDER BY time
```

Or the download API with the researcher key (`download` in `local/keys.json`):

```bash
URL=$(gcloud run services describe cozie-download --region=asia-southeast1 --project=citysyntax-research1 --format='value(status.url)')
curl -H "X-API-Key: $(python -c "import json;print(json.load(open('local/keys.json'))['download'])")" \
  "$URL/download?experiment_id=pilot&start_time=2026-12-01T00:00:00Z&end_time=2027-01-31T23:59:59Z"
```

## Changing the backend

```bash
pip install fastapi httpx pydantic pytest tzdata && pytest tests   # offline tests, no cloud access needed
bash deploy/deploy.sh services                                      # rebuild and redeploy the four services
```

`bash deploy/deploy.sh` (no argument) sets everything up from scratch and is safe to re-run. It refuses to change
the live API keys, because that would break every participant's setup link; see the comments at the top of the
script.

## Keys and privacy

- `local/` is git-ignored. Never commit `keys.json`, `participants.csv` or the setup sheet.
- The write and read keys are inside every participant's setup link, so they only keep strangers out.
  The **download** key reads all study data: keep it to the research team.
- Participant data stays in `asia-southeast1` (BigQuery, Pub/Sub and secrets are all pinned there).
