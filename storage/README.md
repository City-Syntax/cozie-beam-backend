# storage: BigQuery table

All data goes into one table, `survey_data.surveys` by default, created by [`deploy/deploy.sh`](../deploy/deploy.sh)
from [`schema.json`](schema.json) in the deployment's region.

- **Partitioned** by day on `time`: filter on `time` to scan, and pay for, less.
- **Clustered** by `experiment_id`, `participant_id`: filters on these are cheap too.

## Columns

| Column | Type | Meaning |
|---|---|---|
| `time` | TIMESTAMP, required | When the record was made on the phone or watch (UTC in BigQuery). If the app's time could not be read, the server receive time. |
| `experiment_id` | STRING, required | The study, from the setup link (`measurement` in the upload) |
| `participant_id` | STRING, required | From the setup link |
| `tags` | STRING (JSON) | `id_participant`, `id_password`, `id_onesignal` and any other tags the app sends |
| `fields` | STRING (JSON) | Everything else: survey answers (`q_…`), watch survey metadata (`ws_…`), HealthKit values (`ts_…`), device and app info (`si_…`), `transmit_trigger` |
| `received_at` | TIMESTAMP | When the ingest service received the upload |
| `time_raw` | STRING | The app's original time text, only when it could not be parsed |

One upload can hold many records (HealthKit sends batches), and each record is one row. Which fields appear depends
on the record type, so read them with `JSON_VALUE`.

## Example queries

Watch survey answers for one experiment, in Singapore time:

```sql
SELECT DATETIME(time, 'Asia/Singapore') AS time_sgt, participant_id,
       JSON_VALUE(fields, '$.q_thermal') AS thermal,
       JSON_VALUE(fields, '$.ws_latitude') AS lat, JSON_VALUE(fields, '$.ws_longitude') AS lon
FROM survey_data.surveys
WHERE experiment_id = 'pilot'
  AND JSON_VALUE(fields, '$.ws_survey_count') IS NOT NULL
ORDER BY time
```

Which field names a study has produced:

```sql
SELECT key, COUNT(*) AS n
FROM survey_data.surveys, UNNEST(JSON_KEYS(PARSE_JSON(fields))) AS key
WHERE experiment_id = 'pilot'
GROUP BY key ORDER BY n DESC
```

Surveys per participant per day:

```sql
SELECT participant_id, DATE(time, 'Asia/Singapore') AS day, COUNT(*) AS surveys
FROM survey_data.surveys
WHERE experiment_id = 'pilot' AND JSON_VALUE(fields, '$.ws_survey_count') IS NOT NULL
GROUP BY 1, 2 ORDER BY 1, 2
```

## Changing the schema

Add new columns to `schema.json` as `NULLABLE`, then `bq update PROJECT:survey_data.surveys storage/schema.json`.
BigQuery cannot remove or rename columns in place; make a new table and copy the data instead.
