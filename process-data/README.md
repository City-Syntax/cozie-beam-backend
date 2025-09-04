# Process Data Service Deployment Guide

This guide walks you through deploying the Process Data Service for the Cozie Apple Google Backend.  
The service processes data from the Pub/Sub topic and stores it in BigQuery.

## Prerequisites

- Google Cloud Platform (GCP) account with billing enabled
- `gcloud` CLI installed and authenticated
- Project ID
- Required APIs enabled: Cloud Run, Pub/Sub, BigQuery
- Existing Pub/Sub topic (e.g., `survey-ingest`) and subscription
- BigQuery dataset and table (see [storage README](../storage/README.md) for setup)

## Step 1: Navigate to the Process Data Directory

```bash
cd cozie-apple-google-backend/process-data
```

## Step 2: Set Your Google Cloud Project - If Not Already Set

```bash
gcloud config set project PROJECT_ID
```

## Step 3: Enable Required APIs

```bash
gcloud services enable run.googleapis.com pubsub.googleapis.com bigquery.googleapis.com
```

## Step 4: Build and Deploy the Service

Build and deploy the Docker image to Cloud Run:

```bash
gcloud builds submit --tag gcr.io/PROJECT_ID/processor-service
gcloud run deploy processor-service \
  --image gcr.io/PROJECT_ID/processor-service \
  --platform managed \
  --region australia-southeast1 \
  --no-allow-unauthenticated \
  --set-env-vars BQ_DATASET=survey_data,BQ_TABLE=surveys
```

> [!NOTE]  
> Adjust the PROJECT_ID, service name, region, and environment variables as needed.

## Step 5: Set Up Pub/Sub Subscription to Trigger the Service

Create a Pub/Sub subscription that pushes messages to the Cloud Run service:

> [!NOTE]  
> Replace `PROCESSOR_SERVICE_URL` with your deployed service URL and `SERVICE_ACCOUNT_EMAIL` with the correct service account email.

```bash
gcloud pubsub subscriptions create survey-processor-sub \
  --topic=survey-ingest \
  --push-endpoint=https://PROCESSOR_SERVICE_URL \
  --push-auth-service-account=SERVICE_ACCOUNT_EMAIL
```

Grant the service account permission to invoke the Cloud Run service:

```bash
gcloud run services add-iam-policy-binding processor-service \
  --member=serviceAccount:SERVICE_ACCOUNT_EMAIL \
  --role=roles/run.invoker \
  --region=australia-southeast1
```

## Step 6: Verify the Setup

- Check the Cloud Run dashboard for your service URL and status.
- Verify the Pub/Sub subscription in the [Google Cloud Console](https://console.cloud.google.com/cloudpubsub).
- Confirm BigQuery dataset and table exist.

## Troubleshooting

- Permission errors: Ensure your account and service account have Cloud Run, Pub/Sub, and BigQuery rights.
- Deployment errors: Check Docker build logs and Cloud Run error messages.
- Pub/Sub issues: Validate topic, subscription, and IAM permissions.
- BigQuery issues: Confirm dataset/table exist and schema matches expected format.
- For further help, refer to [Cloud Run documentation](https://cloud.google.com/run/docs), [Pub/Sub documentation](https://cloud.google.com/pubsub/docs), and [BigQuery documentation](https://cloud.google.com/bigquery/docs).