# ingest-data (`cozie-ingest`)

Receives every upload from the Cozie app (watch surveys, HealthKit data, location, app and notification logs) and
puts it on the Pub/Sub topic `survey-ingest`. It does no processing, so the app gets an answer quickly even when
BigQuery is slow; [process-data](../process-data/) stores the records.

Deployed by [`deploy/deploy.sh`](../deploy/deploy.sh); public, protected by the write key.

## API

`POST /` or `POST /ingest`, header `x-api-key: <write key>`, body one record or a list of records:

```json
{
  "time": "2026-12-10T14:02:51.578+0800",
  "measurement": "pilot",
  "tags":   {"id_participant": "P01", "id_password": "…", "id_onesignal": "…"},
  "fields": {"ws_survey_count": 3, "q_thermal": "No Change"}
}
```

- `measurement` is the experiment ID. `tags.id_participant` is required; `id_password` and `id_onesignal` default to
  empty. Other tags and all fields are kept as sent.
- Each record is published with an added `received_at` (server time, UTC).

| Response | When |
|---|---|
| `200 {"status": "ok", "count": n}` | Queued |
| `200 {"status": "ignored", "count": 0}` | Empty body (the app's notification logger sometimes sends one) |
| `400` / `422` | Not JSON, or a record is missing `time`, `measurement`, `tags.id_participant` or `fields` |
| `401` | Missing or wrong key |
| `413` | Body over 10 MB |
| `503` | No keys configured: the service refuses everything rather than run open |

`GET /health` returns `{"status": "healthy"}`.

## Configuration

| Variable | Meaning |
|---|---|
| `GCP_PROJECT` | Project that owns the topic |
| `PUBSUB_TOPIC` | Topic name (default `survey-ingest`) |
| `INGEST_API_KEYS` | Accepted write keys, comma-separated; from the secret `cozie-ingest-keys` |

## Try it

```bash
URL=$(gcloud run services describe cozie-ingest --region=asia-southeast1 --format='value(status.url)')
KEY=$(python -c "import json; print(json.load(open('local/keys.json'))['ingest'])")
curl -X POST "$URL/ingest" -H "Content-Type: application/json" -H "x-api-key: $KEY" -d '{
  "time": "2026-12-10T14:02:51.578+0800", "measurement": "smoke_test",
  "tags": {"id_participant": "T01", "id_password": "testpw"},
  "fields": {"ws_survey_count": 1, "q_thermal": "No Change"}}'
```

Use an experiment ID such as `smoke_test` so test rows are easy to leave out of the analysis.
