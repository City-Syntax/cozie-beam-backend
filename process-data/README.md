# process-data (`cozie-process`)

Receives records from the Pub/Sub push subscription `survey-processor-sub` and writes them to the BigQuery table
`survey_data.surveys`, one row per record (see [storage](../storage/)).

Deployed by [`deploy/deploy.sh`](../deploy/deploy.sh). It is **not public**: only the `cozie-push` service account,
which Pub/Sub uses, may call it.

## What it does with each record

| Record | Result |
|---|---|
| Normal | Row with `time` from the app (any ISO 8601 form with an offset, including the app's `+0800` style), `experiment_id` from `measurement`, `participant_id`, `tags` and `fields` as JSON text, and `received_at` |
| Time it cannot read (other format, or no offset) | Stored anyway: `time` = `received_at`, the original text in `time_raw` |
| Missing `measurement`, `tags`, `tags.id_participant` or `fields` | Logged and dropped |
| Unreadable message | Logged and acknowledged |
| BigQuery error | Returns 500; Pub/Sub retries (10 s to 10 min apart). After 10 attempts the message goes to `survey-ingest-dead` |

Dropped records are acknowledged on purpose: retrying a broken record never succeeds, and upstream's version kept
retrying such messages forever.

Rows are inserted with an ID built from the Pub/Sub message ID, so a message delivered twice is usually stored once
(BigQuery de-duplicates on a best-effort basis).

## API

`POST /` with a [Pub/Sub push envelope](https://cloud.google.com/pubsub/docs/push#receive_push) whose `data` is
one record or a list, as published by [ingest-data](../ingest-data/). `GET /health` returns `{"status": "healthy"}`.

## Configuration

| Variable | Meaning |
|---|---|
| `BQ_DATASET` | Dataset (default `survey_data`) |
| `BQ_TABLE` | Table (default `surveys`) |
