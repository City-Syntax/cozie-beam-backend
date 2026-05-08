# Download Data Service Deployment Guide

This guide walks you through deploying the Download Data Service for the Cozie Apple Google Backend.
The service lets authorized users download survey data from BigQuery through an HTTP API.

## Prerequisites

- Google Cloud Platform (GCP) account with billing enabled
- `gcloud` CLI installed and authenticated
- Project ID
- Required APIs enabled: Cloud Run and BigQuery
- BigQuery dataset and table (see [storage README](../storage/README.md) for setup)
- A service account with permission to query the BigQuery table

## Step 1: Navigate to the Download Data Directory

```bash
cd cozie-apple-google-backend/download-data
```

## Step 2: Set Your Google Cloud Project - If Not Already Set

```bash
gcloud config set project PROJECT_ID
```

## Step 3: Enable Required APIs

```bash
gcloud services enable run.googleapis.com bigquery.googleapis.com
```

## Step 4: Build and Deploy the Service

Build and deploy the Docker image to Cloud Run:

```bash
gcloud builds submit --tag gcr.io/PROJECT_ID/download-data-service
gcloud run deploy download-data-service \
  --image gcr.io/PROJECT_ID/download-data-service \
  --platform managed \
  --region australia-southeast1 \
  --allow-unauthenticated \
  --set-env-vars BQ_DATASET=survey_data,BQ_TABLE=surveys,DOWNLOAD_API_KEY=YOUR_API_KEY
```

> [!NOTE]
> Adjust the PROJECT_ID, service name, region, and environment variables as needed.
> The service validates `X-API-Key` internally. Store `DOWNLOAD_API_KEY` securely and rotate it when needed.

## Step 5: Query Data

The `/download` endpoint requires `start_time`, `end_time`, and the `X-API-Key` request header.
The time range is inclusive and must include timezone offsets.

```bash
curl -H "X-API-Key: YOUR_API_KEY" \
  "https://DOWNLOAD_SERVICE_URL/download?start_time=2026-05-01T00:00:00Z&end_time=2026-05-07T23:59:59Z"
```

Optional filters:

```bash
curl -H "X-API-Key: YOUR_API_KEY" \
  "https://DOWNLOAD_SERVICE_URL/download?start_time=2026-05-01T00:00:00Z&end_time=2026-05-07T23:59:59Z&experiment_id=dev&participant_id=dev01"
```

Example response:

```json
{
  "count": 1,
  "data": [
    {
      "time": "2026-05-07T10:00:00+00:00",
      "experiment_id": "dev",
      "participant_id": "dev01",
      "tags": {},
      "fields": {}
    }
  ]
}
```

## Operational Notes

- The service does not impose an API-level row limit.
- Large downloads can hit Cloud Run timeout or response-size limits.
- Broad time ranges can increase BigQuery scan cost, even with the partitioned `time` field.
- Use the narrowest practical `start_time` and `end_time` range.

## Troubleshooting

- Authentication errors: Confirm the request includes the correct `X-API-Key` header and `DOWNLOAD_API_KEY` is configured.
- Permission errors: Ensure the Cloud Run service account has BigQuery query permissions.
- BigQuery issues: Confirm dataset/table names and schema match the storage setup.
- Timeout or response errors: Reduce the time range or add `experiment_id` and `participant_id` filters.
