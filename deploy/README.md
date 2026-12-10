# Deploying and running the backend

Everything here is done by [`deploy.sh`](deploy.sh); this page explains what it does, how to update a running
deployment, and what to do when something goes wrong. For running a study on an existing deployment, see the
[main README](../README.md#running-a-study).

## Requirements

- A Google Cloud project with billing enabled. You need **Owner** on it (the script creates service accounts and
  grants roles).
- The organisation policy must allow public Cloud Run services (`allUsers`), because the Cozie app cannot sign in to
  Google. If your organisation uses *domain-restricted sharing* (`iam.allowedPolicyMemberDomains`), ask an admin for
  an exception on this project.
- The [Google Cloud CLI](https://cloud.google.com/sdk/docs/install) with `gcloud` and `bq`, signed in
  (`gcloud auth login`).
- bash (macOS/Linux terminal, or Git Bash on Windows) and Python 3.10+.

## First deploy

```bash
python deploy/make_keys.py                     # writes local/keys.json with new random keys
PROJECT=your-project bash deploy/deploy.sh     # 10-15 minutes; prints the four service URLs at the end
```

Then test it with a pilot: `cp deploy/study.example.json local/study.json`, set `project` and `experiment_id`,
run `python deploy/make_setup_links.py local/study.json`, and do one survey from a phone.

### Settings

Set these as environment variables before `bash deploy/deploy.sh`:

| Variable | Default | Meaning |
|---|---|---|
| `PROJECT` | `citysyntax-research1` | Google Cloud project ID |
| `REGION` | `asia-southeast1` | Region for every resource (Cloud Run, BigQuery, Pub/Sub storage, secrets) |
| `DATASET`, `TABLE` | `survey_data`, `surveys` | BigQuery names |
| `DISPLAY_TZ` | `Asia/Singapore` | Time zone of the times shown on the app's Data tab |
| `ROTATE_KEYS` | unset | Set to `1` to replace live API keys (see [Keys](#keys)) |
| `GCLOUD_BIN` | found on `PATH` | Folder containing `gcloud` and `bq`, if they are not on `PATH` |
| `PYTHON` | `python3` or `python` | Python to use |
| `CLOUDSDK_CORE_CUSTOM_CA_CERTS_FILE` | unset | Trusted roots file, if antivirus or a proxy intercepts HTTPS (see [Troubleshooting](#troubleshooting)) |

## What it creates

| Kind | Name | Purpose |
|---|---|---|
| APIs | Cloud Run, Pub/Sub, BigQuery, Cloud Build, Artifact Registry, Secret Manager, IAM | |
| Service account | `cozie-ingest` | Runs `cozie-ingest`; may publish to `survey-ingest` |
| Service account | `cozie-process` | Runs `cozie-process`; may write to the dataset |
| Service account | `cozie-read` | Runs `cozie-app-read` and `cozie-download`; may read the dataset and run queries |
| Service account | `cozie-push` | Identity Pub/Sub uses to call `cozie-process` |
| Service account | `cozie-build` | Cloud Build identity for building the containers |
| BigQuery | `survey_data.surveys` | Partitioned by day on `time`, clustered by `experiment_id`, `participant_id` |
| Secrets | `cozie-ingest-keys`, `cozie-read-keys`, `cozie-download-keys` | API keys; each readable only by the service that needs it |
| Pub/Sub topic | `survey-ingest` | Queue between ingest and processing |
| Pub/Sub subscription | `survey-processor-sub` | Pushes to `cozie-process`; retries 10 s to 10 min, 10 attempts, then dead-letters |
| Pub/Sub topic + subscription | `survey-ingest-dead`, `survey-ingest-dead-hold` | Messages that failed 10 times, kept 7 days |
| Cloud Run | `cozie-ingest`, `cozie-process`, `cozie-app-read`, `cozie-download` | 1 vCPU, 512 MiB, 0 to 5 instances, 40 requests per instance |

Cloud Run builds the containers from source with Cloud Build and stores the images in an Artifact Registry
repository called `cloud-run-source-deploy` in the same region.

## Updating

After changing code or the survey files in `app-read/surveys/`:

```bash
pytest tests                       # offline tests
bash deploy/deploy.sh services     # rebuild and redeploy the four services only
```

On a machine that did not make the keys, run `python deploy/fetch_keys.py` first. Running the full
`bash deploy/deploy.sh` again is also safe: it only creates what is missing and updates settings.

Changing the table schema: add new columns to [`storage/schema.json`](../storage/schema.json) as `NULLABLE`, then
`bq update PROJECT:survey_data.surveys storage/schema.json`. BigQuery cannot remove or rename columns in place.

## Keys

| Key | Where it goes | Who should have it |
|---|---|---|
| `ingest` (write key) | Every participant's setup link | Anyone with a link; it only lets them upload |
| `read` | Every participant's setup link | Anyone with a link; reads return a participant's own counts only, and only with their password |
| `download` | Researchers' `local/keys.json` | The research team only: it downloads all study data |

`local/keys.json` holds all three. The live copies are the Secret Manager secrets; `fetch_keys.py` copies them down.

The script refuses to change a live key, because every existing setup link carries the write and read keys. To
replace keys on purpose (for example after a leak), edit or regenerate `local/keys.json`
(`python deploy/make_keys.py --force`), run `ROTATE_KEYS=1 bash deploy/deploy.sh`, then give every participant a
new link: their old links stop working at once.

To give another researcher a download key limited to some experiments, add an entry to the `download_json` value in
`local/keys.json`:

```json
{"keys": [
  {"name": "study-owner", "key": "...", "experiment_ids": ["*"]},
  {"name": "partner-lab", "key": "NEW_LONG_RANDOM_KEY", "experiment_ids": ["pilot"]}
]}
```

then run `ROTATE_KEYS=1 bash deploy/deploy.sh` (this only adds the new key; the app's keys are unchanged).

## Watching it

- Logs: Cloud Run → service → Logs, or
  `gcloud logging read 'resource.labels.service_name="cozie-ingest"' --limit 50 --project PROJECT`.
  Rejected uploads (wrong key, malformed JSON) and dropped records are logged with the reason.
- Upload delay: `received_at - time` in BigQuery shows how long phones held data before sending.
- Dead letters (records that failed to reach BigQuery 10 times):
  `gcloud pubsub subscriptions pull survey-ingest-dead-hold --limit 10 --project PROJECT`
  (without `--auto-ack`, so they stay). Normally empty.

## Troubleshooting

| Symptom | Cause and fix |
|---|---|
| `bq` hangs or `gcloud` reports certificate errors | Antivirus or a proxy intercepts HTTPS. Export your system's trusted roots to a `.pem` file and set `CLOUDSDK_CORE_CUSTOM_CA_CERTS_FILE` to it; the script passes it to `bq` too. |
| Build fails with permission errors | The `cozie-build` account is missing a role; rerun the full `bash deploy/deploy.sh`. |
| `--allow-unauthenticated` fails, or the app gets 403 | The organisation blocks public services; see [Requirements](#requirements). |
| Script stops with "differs from the live secret" | Your `local/keys.json` is not the live one. Run `python deploy/fetch_keys.py --force`. |
| App's Data tab shows nothing or an error | Wrong read URL/key in the setup link, or the participant's password differs from the one their data was sent with. Check `cozie-app-read` logs. |
| The app shows a different survey than yours | The survey title matches a built-in Cozie survey; pick another title. |
| Rows appear with `time_raw` set | The app sent a time it could not read; `time` is then the server receive time. |

## Cost

All services scale to zero when idle and are capped at 5 instances, and a Data tab read is capped at 2 GB billed.
For a study with tens of participants, Cloud Run, Pub/Sub and BigQuery usually stay within Google Cloud's free
tiers; expect a few US dollars a month at most. Set a [budget alert](https://cloud.google.com/billing/docs/how-to/budgets)
on the project if you want a hard warning.

## Removing it

This deletes all study data. Export what you need first.

```bash
P=your-project R=asia-southeast1
for s in cozie-ingest cozie-process cozie-app-read cozie-download; do gcloud run services delete $s --region=$R --project=$P --quiet; done
gcloud pubsub subscriptions delete survey-processor-sub survey-ingest-dead-hold --project=$P --quiet
gcloud pubsub topics delete survey-ingest survey-ingest-dead --project=$P --quiet
gcloud secrets delete cozie-ingest-keys --project=$P --quiet
gcloud secrets delete cozie-read-keys --project=$P --quiet
gcloud secrets delete cozie-download-keys --project=$P --quiet
bq rm -r -f --dataset $P:survey_data
for a in cozie-ingest cozie-process cozie-read cozie-push cozie-build; do gcloud iam service-accounts delete $a@$P.iam.gserviceaccount.com --project=$P --quiet; done
```
