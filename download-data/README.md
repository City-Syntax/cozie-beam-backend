# Download Data Service Deployment Guide

This guide walks you through deploying the Download Data Service for the Cozie Apple Google Backend.
The service lets authorized users download survey data from BigQuery through an HTTP API.

## Prerequisites

- Google Cloud Platform (GCP) account with billing enabled
- `gcloud` CLI installed and authenticated
- Project ID
- Required APIs enabled: Cloud Run, Cloud Build, BigQuery, and Secret Manager
- BigQuery dataset and table (see [storage README](../storage/README.md) for setup)
- A service account with permission to query the BigQuery table

## Step 1: Navigate to the Download Data Directory

```bash
cd cozie-apple-google-backend/download-data
```

## Step 2: Set Your Google Cloud Project - If Not Already Set

```bash
gcloud config set project PROJECT_ID
export GCP_PROJECT=PROJECT_ID
```

For local development, configure Application Default Credentials:

```bash
gcloud auth application-default login
gcloud auth application-default set-quota-project PROJECT_ID
```

## Step 3: Enable Required APIs

```bash
gcloud services enable \
  run.googleapis.com \
  cloudbuild.googleapis.com \
  bigquery.googleapis.com \
  secretmanager.googleapis.com
```

## Step 4: Configure API Keys

Create long random API keys and map each key to the experiment IDs it may query.

```bash
openssl rand -base64 32
```

Create a local JSON file for the allowlist:

```bash
cat > /tmp/download_api_keys.json <<'EOF'
{
  "keys": [
    {
      "name": "researcher-a",
      "key": "REPLACE_WITH_LONG_RANDOM_SECRET",
      "experiment_ids": ["dev"]
    }
  ]
}
EOF
```

Store the allowlist in Secret Manager:

```bash
gcloud secrets create download-api-keys \
  --replication-policy=automatic \
  --data-file=/tmp/download_api_keys.json
```

Grant the Cloud Run service account access to the secret. Replace
`SERVICE_ACCOUNT_EMAIL` with the service account used by the download service.
If you do not pass `--service-account` during deployment, Cloud Run commonly uses
the Compute Engine default service account:

```bash
PROJECT_NUMBER=$(gcloud projects describe PROJECT_ID --format="value(projectNumber)")
SERVICE_ACCOUNT_EMAIL="${PROJECT_NUMBER}-compute@developer.gserviceaccount.com"
```

```bash
gcloud secrets add-iam-policy-binding download-api-keys \
  --member="serviceAccount:SERVICE_ACCOUNT_EMAIL" \
  --role="roles/secretmanager.secretAccessor"
```

## Step 5: Build and Deploy the Service

Build and deploy the Docker image to Cloud Run:

```bash
gcloud builds submit --tag gcr.io/PROJECT_ID/download-data-service
gcloud run deploy download-data-service \
  --image gcr.io/PROJECT_ID/download-data-service \
  --platform managed \
  --region australia-southeast1 \
  --allow-unauthenticated \
  --set-env-vars BQ_DATASET=survey_data,BQ_TABLE=surveys \
  --set-secrets DOWNLOAD_API_KEYS_JSON=download-api-keys:latest
```

> [!NOTE]
> Adjust the PROJECT_ID, service name, region, and environment variables as needed.
> The service validates `X-API-Key` internally against `DOWNLOAD_API_KEYS_JSON`.
> The old singular `DOWNLOAD_API_KEY` setting is no longer used.

## Step 6: Query Data

The `/download` endpoint requires `start_time`, `end_time`, `experiment_id`, and
the `X-API-Key` request header.
The time range is inclusive and must include timezone offsets.

```bash
curl -H "X-API-Key: YOUR_API_KEY" \
  "https://DOWNLOAD_SERVICE_URL/download?start_time=2026-05-01T00:00:00Z&end_time=2026-05-07T23:59:59Z&experiment_id=dev"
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
- Each API key can query only the `experiment_id` values listed for that key.
- To rotate or update keys, edit the JSON allowlist, add a new Secret Manager
  version, and update or redeploy the Cloud Run service:
  ```bash
  gcloud secrets versions add download-api-keys \
    --data-file=/tmp/download_api_keys.json

  gcloud run services update download-data-service \
    --region australia-southeast1 \
    --set-secrets DOWNLOAD_API_KEYS_JSON=download-api-keys:latest
  ```

## Troubleshooting

- Secret Manager API errors during deploy:
  ```bash
  gcloud config set project PROJECT_ID
  gcloud services enable secretmanager.googleapis.com --project=PROJECT_ID
  gcloud services list --enabled \
    --filter="name:secretmanager.googleapis.com" \
    --project=PROJECT_ID
  ```
  If the API was just enabled, wait a few minutes and retry deployment.
- Missing Secret Manager secret:
  ```bash
  gcloud secrets describe download-api-keys --project=PROJECT_ID
  ```
  If it does not exist, create it with the command in Step 4.
- Public Cloud Run access errors after deployment:
  ```bash
  gcloud beta run services add-iam-policy-binding download-data-service \
    --region=australia-southeast1 \
    --member=allUsers \
    --role=roles/run.invoker \
    --project=PROJECT_ID
  ```
  If this is blocked by an organization policy, redeploy without
  `--allow-unauthenticated` and call the service with a Google identity token.
- Permission denied while making the service public:
  ```text
  Permission 'run.services.setIamPolicy' denied
  ```
  The active account can deploy the service but cannot update its IAM policy.
  Ask a project owner/admin to either run the public access command above or
  grant the deployer a role that includes `run.services.setIamPolicy`.
  For private testing, ask the admin to grant your user `roles/run.invoker` on
  the service, then call it with an identity token.
- Authentication errors: Confirm the request includes the correct `X-API-Key`
  header and `DOWNLOAD_API_KEYS_JSON` is configured.
- Authorization errors: Confirm the API key's `experiment_ids` list includes
  the requested `experiment_id`.
- Permission errors: Ensure the Cloud Run service account has BigQuery query permissions.
- BigQuery issues: Confirm dataset/table names and schema match the storage setup.
- Timeout or response errors: Reduce the time range or add `experiment_id` and `participant_id` filters.
