# Ingest Data Service Deployment Guide

This guide walks you through deploying the Ingest Data Service for the Cozie Apple Google Backend. 
The service ingests and processes data from the Cozie Apple applications and publishes it to a Pub/Sub topic.
The Pub/Sub topic is needed to que and consume the data while not blocking the ingestion process.

## Prerequisites

- Google Cloud Platform (GCP) account with billing enabled
- `gcloud` CLI installed and authenticated
- Project ID
- Required APIs enabled: Cloud Run, Pub/Sub

## Step 1: Navigate to the Ingest Data Directory

```bash
cd cozie-apple-google-backend/ingest-data
```

## Step 2: Set Your Google Cloud Project - If Not Already Set

```bash
gcloud config set project PROJECT_ID
```

## Step 3: Enable Required APIs

```bash
gcloud services enable run.googleapis.com pubsub.googleapis.com
```

## Step 4: Build and Deploy the Service

Build and deploy the Docker image to Cloud Run:

```bash
gcloud builds submit --tag gcr.io/PROJECT_ID/ingest-service
gcloud run deploy ingest-service \
  --image gcr.io/PROJECT_ID/ingest-service \
  --platform managed \
  --region australia-southeast1 \
  --allow-unauthenticated \
  --set-env-vars GCP_PROJECT=PROJECT_ID,PUBSUB_TOPIC=survey-ingest
```

> [!NOTE]  
> Adjust the PROJECT_ID, service name = ingest-service, region, and environment variables as needed.

## Step 5: Create Pub/Sub Topic and Subscription

Create a topic and subscription for ingest events:

```bash
gcloud pubsub topics create survey-ingest
gcloud pubsub subscriptions create survey-ingest-sub --topic=survey-ingest
```

## Step 6: Verify the Setup

Check the Cloud Run dashboard for your service URL and status.  
Verify the Pub/Sub topic and subscription in the [Google Cloud Console](https://console.cloud.google.com/cloudpubsub).

## Step 7: Test the Deployment

### Test the Ingest Service

Send a test request to the deployed service (replace `INGEST_URL` with your actual service URL).
Alternatively, you can simply complete a Cozie survey using your Apple Watch. 
Make sure the `API Write URL` in the Cozie iPhone app is set to your deployed Ingest Data Service URL.

```bash
curl -X POST https://INGEST_URL/ingest \
  -H "Content-Type: application/json" \
  -d '[
    {
      "time":"2022-09-01T07:02:51.578+0800",
      "measurement":"dev",
      "tags":{
         "id_onesignal":"35E2A783-35DA-4C5F-B54E-5DAC30B6E860",
         "id_participant":"dev01",
         "id_password":"5DAC30B6E86"
      },
      "fields":{
         "ws_survey_count":3,
         "ws_timestamp_start":"2022-09-02T05:03:21.066+0800"
      }
    }
  ]'
```

## Troubleshooting

- Permission errors: Ensure your account has Cloud Run and Pub/Sub admin rights.
- Deployment errors: Check Docker build logs and Cloud Run error messages.
- Pub/Sub issues: Validate topic and subscription names, and check IAM permissions.
- For further help, refer to the [Cloud Run documentation](https://cloud.google.com/run/docs) and [Pub/Sub documentation](https://cloud.google.com/pubsub/docs).