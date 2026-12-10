# cozie-beam-backend

A self-hosted backend for the [Cozie](https://cozie-apple.app) Apple Watch survey app, on Google Cloud.

Participants install the normal **Cozie** app from the App Store and scan a setup QR code. From then on their watch
survey answers, phone and watch sensor data and HealthKit data go to **your** Google Cloud project, not to a shared
server. City-Syntax runs it in Singapore (`asia-southeast1`) for its own studies; anyone can deploy it to their own
project.

It is based on [cozie-app/cozie-apple-google-backend](https://github.com/cozie-app/cozie-apple-google-backend), with
security and reliability fixes, a read API for the app's Data tab, survey hosting, a one-command deploy and a
participant setup-link generator. See [What's different from upstream](#whats-different-from-upstream).

**New to the team?** Start with [ONBOARDING.md](ONBOARDING.md). Coding agents: see [AGENTS.md](AGENTS.md).

## How it works

```
iPhone / Watch ──POST──▶ cozie-ingest ──▶ Pub/Sub survey-ingest ──push──▶ cozie-process ──▶ BigQuery survey_data.surveys
      │                                           └── after 10 failed tries ──▶ survey-ingest-dead (kept 7 days)
      └─────GET──▶ cozie-app-read   counts for the app's Data tab; serves /surveys/<name>.json
researcher ─GET──▶ cozie-download   /download, researcher key only
```

| Service | Folder | Who calls it | Auth |
|---|---|---|---|
| `cozie-ingest` | [ingest-data](ingest-data/) | the app, for every upload | `x-api-key` (write key) |
| `cozie-process` | [process-data](process-data/) | Pub/Sub push only | Google identity token; not public |
| `cozie-app-read` | [app-read](app-read/) | the app's Data tab; the app fetching its survey | `x-api-key` (read key); survey files are public |
| `cozie-download` | [download-data](download-data/) | researchers | `X-API-Key` (download key) |

Data lands in one BigQuery table, one row per record, described in [storage](storage/). Every service scales to
zero when idle and is capped at 5 instances, so a study with tens of participants costs a few US dollars a month
or less.

## Running a study

You need:

- Access to the Google Cloud project that runs the backend. For City-Syntax's deployment (`citysyntax-research1`),
  ask the project owner for **Secret Manager Secret Accessor**, **Cloud Run Viewer**, **BigQuery Data Viewer** and
  **BigQuery Job User**.
- The [Google Cloud CLI](https://cloud.google.com/sdk/docs/install), signed in: `gcloud auth login`.
- Python 3.10+.

```bash
git clone https://github.com/City-Syntax/cozie-beam-backend.git
cd cozie-beam-backend
pip install qrcode                       # optional: QR codes on the setup sheet

python deploy/fetch_keys.py              # copies the live API keys into local/keys.json (git-ignored)
cp deploy/study.example.json local/study.json
# edit local/study.json (see the table below)
python deploy/make_setup_links.py local/study.json
```

This writes `local/setup/index.html`: one QR code per participant (P01, P02…), ready to print or show on screen.

For a deployment in another project, add `--project YOUR_PROJECT` to `fetch_keys.py` and set `project` in
`study.json`.

### Setting up a participant

The Cozie app on the App Store needs no changes. Each participant's QR code points it at this backend.

1. **Install.** The participant installs **Cozie** from the App Store on an iPhone paired with an Apple Watch.
2. **Scan straight away.** They point the **iPhone camera** at **their own** QR code and tap *Open in Cozie*.
   Ideally this is the first time the app opens.
3. **Done.** The app now has your backend, their participant ID and password, the experiment ID, your watch survey
   and your reminder times.

> [!IMPORTANT]
> A freshly installed Cozie app sends data to the **Cozie team's server**, whose address is built into the app.
> Anything sent before the QR code is scanned (HealthKit data once access is granted, or a watch survey) goes there,
> not to you. Ask participants to scan before doing anything else in the app: "install, then scan before opening
> the app".

**Check it worked**, in the app:

- **Advanced** tab (cloud icon): *API Write URL* starts with `https://cozie-ingest-…run.app`, not
  `…lambda-url.ap-southeast-1.on.aws` (the Cozie team's server). *Watch Survey Link* points at
  `…cozie-app-read…/surveys/…`.
- **Data** tab, after their first watch survey: *Valid Survey Count* is 1 and *Last Data Received* shows the time.

**Without a QR code:** in the Advanced tab, tap each entry and type *API Write URL*, *API Write Key*, *API Read
URL*, *API Read Key* and *Participant Password* from their row in `participants.csv` and `local/keys.json`. Set the
participant and experiment IDs in the Settings tab. This works, but long keys are easy to mistype, so use it only as
a fallback.

**Links instead of QR codes:** each card on the sheet also has the `cozie://…` link, which does the same when tapped on
the iPhone. Many email and chat apps do not make `cozie://` links tappable, so a QR code shown in person or on paper
is the most reliable way.

Participants can see the write and read keys in their Advanced tab. That is expected: those keys only allow uploading
and reading their own counts. The download key, which reads everyone's data, is never in the app.

### Study settings (`local/study.json`)

| Setting | Meaning |
|---|---|
| `experiment_id` | Name of the study. Every stored row carries it. Use a new one per study or pilot. |
| `participant_count` + `participant_prefix`, or `participants` | Makes IDs `P01`, `P02`… or uses your own list. |
| `watch_survey` | A file in [app-read/surveys](app-read/surveys/), or the full URL of a survey JSON. |
| `watch_survey_title` | Title shown in the app. **Must not** be a built-in Cozie survey name ("Thermal (short)", "Thermal (long)", "Demo", "Noise and privacy", "Movement", "Privacy", "Infection Risk"): for those, the app ignores your URL and loads the Cozie team's copy. The script refuses them. |
| `wss_goal`, `wss_time_out` | Target number of watch surveys (shown on the Data tab); Cozie's watch survey time-out setting in minutes (default 55). |
| `wss_reminder_enabled`, `wss_reminder_interval` | Watch reminders on/off; minutes between reminders. |
| `wss_participation_days`, `wss_participation_time_start`, `wss_participation_time_end` | When reminders fire, e.g. `Mo,Tu,We,Th,Fr`, `09:00`, `18:00`. |
| `pss_reminder_enabled`, `pss_reminder_days`, `pss_reminder_time`, `phone_survey_url` | Optional phone survey and its reminder. |
| `cutoff_time`, `distance_filter` | Optional: how many days of past HealthKit data the app sends at most (app default 3); how far the phone must move, in metres, before it records a new location. |
| `project`, `region` | Where the backend runs; used to look up the service URLs. |

The setup links carry each participant's password. The passwords are saved in `local/setup/participants.csv` and
reused on every run, so links stay the same. That file exists only on the machine that made the links: if a teammate
made the links for an experiment, get their `participants.csv` before regenerating, or the new links get new
passwords.

To use your own survey, add its JSON to [app-read/surveys](app-read/surveys/), redeploy
(`bash deploy/deploy.sh services`) and set `watch_survey` to the file name. The format is the same as the
[Cozie watch surveys](https://github.com/cozie-app/cozie-apple/tree/master/Watch%20Surveys) (strict JSON: no
trailing commas).

### Getting the data

In the [BigQuery console](https://console.cloud.google.com/bigquery), dataset `survey_data`, table `surveys`.
`tags` and `fields` hold JSON text:

```sql
SELECT time, participant_id,
       JSON_VALUE(fields, '$.q_thermal') AS thermal
FROM survey_data.surveys
WHERE experiment_id = 'pilot'
  AND JSON_VALUE(fields, '$.ws_survey_count') IS NOT NULL   -- watch surveys only
ORDER BY time
```

From Python: `python query_data.py --experiment pilot` (prints recent rows; see the script for options).

Or with the download API and the researcher key (`download` in `local/keys.json`):

```bash
URL=$(gcloud run services describe cozie-download --region=asia-southeast1 --format='value(status.url)')
KEY=$(python -c "import json; print(json.load(open('local/keys.json'))['download'])")
curl -H "X-API-Key: $KEY" \
  "$URL/download?experiment_id=pilot&start_time=2026-12-01T00:00:00Z&end_time=2027-01-31T23:59:59Z"
```

## Deploying your own

One script sets up everything in a Google Cloud project: APIs, service accounts and roles, the BigQuery
dataset and table, Pub/Sub topics with a dead-letter queue, Secret Manager secrets and the four Cloud Run services.
It is safe to re-run.

```bash
python deploy/make_keys.py                                  # new keys in local/keys.json (new project only)
PROJECT=your-project REGION=asia-southeast1 bash deploy/deploy.sh
```

Requirements, what gets created, updating, keys and troubleshooting: [deploy/README.md](deploy/README.md).

## Development

```bash
pip install fastapi httpx pydantic pytest tzdata
pytest tests                       # offline: Google Cloud clients are faked, no credentials needed
bash deploy/deploy.sh services     # rebuild and redeploy the four services
```

Or with [uv](https://docs.astral.sh/uv/): `uv sync` then `uv run pytest tests`.

## Security and privacy

- `local/` is git-ignored. Never commit `keys.json`, `participants.csv` or the setup sheet.
- The write and read keys are inside every participant's setup link, so they only keep out people who don't have a
  link. The **download** key reads all study data: keep it to the research team.
- A participant's Data tab counts are only returned when their password matches, so a participant ID alone reveals
  nothing.
- The processing service is not public; only Pub/Sub can call it.
- Data stays in the chosen region: BigQuery, Pub/Sub message storage and the secrets are all pinned to it.
- Check that your ethics approval covers where participant data is stored and who processes it.

## Limitations

- Participants use the Cozie app published by the Cozie team on the App Store. This backend does not change the app.
- Push notifications that a researcher sends on demand go through the Cozie team's OneSignal account, whose ID is
  built into the app, so this backend cannot send them. Scheduled survey reminders still work: the phone schedules
  them itself.
- To remove both dependencies, build the [Cozie iOS app](https://github.com/cozie-app/cozie-apple) under your own
  Apple developer account with your own OneSignal app.

## What's different from upstream

| Where | Change | Why |
|---|---|---|
| ingest-data | Checks the `x-api-key` the app sends | Upstream accepted uploads from anyone who knew the URL |
| ingest-data | Accepts `/` and `/ingest`; empty bodies; missing `id_onesignal`; keeps extra tags; adds `received_at` | Matches what the app actually sends |
| process-data | Reads several time formats; unreadable times are kept in `time_raw` | Upstream failed on any other format |
| process-data | Malformed records are logged and acknowledged; BigQuery failures retry, then go to a dead-letter topic | Upstream could retry one bad message forever |
| process-data | BigQuery insert IDs from the Pub/Sub message ID | Fewer duplicate rows on redelivery |
| app-read | New: the read API behind the app's Data tab, and hosting for survey files | Upstream had neither, so the Data tab showed nothing |
| download-data | `"*"` in a key's `experiment_ids` allows every experiment | One owner key for all studies |
| storage | `received_at` and `time_raw` columns; table clustered by experiment and participant | Upload delay visible; cheaper per-participant reads |
| deploy | `deploy.sh`, key scripts, setup-link generator; Artifact Registry builds; region-pinned resources | Replaces the manual `gcr.io` steps |
| tests | Offline tests for all three Python services | |

## License and credits

MIT, see [LICENSE](LICENSE). The original backend is by the
[Cozie team](https://github.com/cozie-app) (Federico Tartarini, Yehui Huang and contributors); Cozie itself is by
the [Cozie project](https://cozie-apple.app). This repository is maintained by City-Syntax and is not an official
Cozie project.
