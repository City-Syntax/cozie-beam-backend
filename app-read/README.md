# app-read (`cozie-app-read`)

Two jobs for the Cozie app:

1. **Data tab.** When a participant opens the app's Data tab, the app asks this service for their survey counts.
2. **Survey files.** The app downloads its watch survey from the URL in its setup link; this service serves the
   surveys in [`surveys/`](surveys/), so a study does not depend on anyone's GitHub.

Deployed by [`deploy/deploy.sh`](../deploy/deploy.sh); public. Runs as the `cozie-read` service account (BigQuery read
and query only).

## API

### `GET /` (Data tab)

Header `x-api-key: <read key>`; parameters `id_participant`, `id_experiment`, `id_password` (sent by the app).

Current app versions send no `request` parameter and get rows to display:

```json
[
  {"label": "Valid Survey Count",   "data": "12"},
  {"label": "Invalid Survey Count", "data": "1"},
  {"label": "Last Watch Survey",    "data": "10.12.2026 - 14:02"},
  {"label": "Last Data Received",   "data": "10.12.2026 - 14:05"}
]
```

Older app versions send `request=["ws_survey_count_valid", …]` and get an object with those keys, all strings, times
in UTC.

- Only rows whose stored `id_password` matches are counted, so another participant's ID alone returns zeros.
- A watch survey is a row whose `fields` has `ws_survey_count`. Surveys with the same start time
  (`ws_timestamp_start`) count once; the repeats are reported as invalid.
- Counts cover the last `LOOKBACK_DAYS` days. Each request is one small BigQuery query, capped at 2 GB billed.

`401` for a missing or wrong key, `400` without `id_participant` or `id_experiment`, `500` if the query fails.

### `GET /surveys/<name>.json`

Returns `surveys/<name>.json` unchanged. No key: survey files hold questions only. `404` for anything else.

`GET /health` returns `{"status": "healthy"}`.

## Adding a survey

Put the JSON in `surveys/` (strict JSON, same format as the
[Cozie watch surveys](https://github.com/cozie-app/cozie-apple/tree/master/Watch%20Surveys)), redeploy with
`bash deploy/deploy.sh services`, and set `watch_survey` to its file name in `local/study.json`. Included:
`watch_survey_thermal_short.json`, `watch_survey_thermal_long.json`, `watch_survey_weather_short.json`, copied
from Cozie.

## Configuration

| Variable | Meaning |
|---|---|
| `READ_API_KEYS` | Accepted read keys, comma-separated; from the secret `cozie-read-keys` |
| `BQ_DATASET`, `BQ_TABLE` | Table to count from (defaults `survey_data`, `surveys`) |
| `DISPLAY_TZ` | Time zone for Data tab times (default `Asia/Singapore`) |
| `LOOKBACK_DAYS` | How far back to count (default 730) |
