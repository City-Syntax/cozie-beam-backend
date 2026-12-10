# download-data (`cozie-download`)

Lets researchers download stored data over HTTP, without BigQuery access. Each download key is limited to a list of
experiment IDs, so a key can be shared with a partner for one study only.

Deployed by [`deploy/deploy.sh`](../deploy/deploy.sh); public, protected by download keys. Runs as the `cozie-read`
service account (BigQuery read and query only).

## API

`GET /download`, header `X-API-Key: <download key>`

| Parameter | Required | Meaning |
|---|---|---|
| `experiment_id` | yes | Experiment to download |
| `start_time`, `end_time` | yes | Inclusive range of `time`, RFC 3339 with a time zone, e.g. `2026-12-01T00:00:00Z` or `2026-12-01T00:00:00+08:00` |
| `participant_id` | no | One participant only |

Response: `{"count": n, "data": [{"time", "experiment_id", "participant_id", "tags", "fields"}, …]}`, oldest first,
with `tags` and `fields` as JSON objects.

| Status | When |
|---|---|
| 400 | Missing parameters, a time without a zone, or start after end |
| 401 | Missing or unknown key |
| 403 | The key is not allowed this experiment |
| 500 | BigQuery error or the service is misconfigured |

`GET /health` returns `{"status": "healthy"}`.

```bash
URL=$(gcloud run services describe cozie-download --region=asia-southeast1 --format='value(status.url)')
KEY=$(python -c "import json; print(json.load(open('local/keys.json'))['download'])")
curl -H "X-API-Key: $KEY" \
  "$URL/download?experiment_id=pilot&start_time=2026-12-01T00:00:00Z&end_time=2026-12-31T23:59:59Z" > pilot_december.json
```

There is no row limit, so very large ranges can hit Cloud Run's 120-second timeout or 32 MB response limit. Download
a month or a participant at a time, or query BigQuery directly for bulk exports.

## Keys

`DOWNLOAD_API_KEYS_JSON` (from the secret `cozie-download-keys`, made from `download_json` in `local/keys.json`):

```json
{"keys": [
  {"name": "study-owner", "key": "…", "experiment_ids": ["*"]},
  {"name": "partner-lab", "key": "…", "experiment_ids": ["pilot", "study-2"]}
]}
```

`"*"` allows every experiment. Keys are compared in constant time; names are only labels. How to add a key:
[deploy/README.md](../deploy/README.md#keys).

## Configuration

| Variable | Meaning |
|---|---|
| `GCP_PROJECT` | Project to query |
| `BQ_DATASET`, `BQ_TABLE` | Table to read (defaults `survey_data`, `surveys`) |
| `DOWNLOAD_API_KEYS_JSON` | Key list, above |
