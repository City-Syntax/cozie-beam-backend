# Deployment Instructions for Ingest Data Service

This document provides step-by-step instructions to deploy the Ingest Data Service for the Cozie Apple Google Backend project. 
The service is responsible for ingesting data from various sources and processing it for further use.

## Prerequisites
Before starting the deployment, ensure you have the following prerequisites in place:
- A Google Cloud Platform (GCP) account with necessary permissions.
- Google Cloud SDK installed and configured on your local machine.
- Billing enabled for your GCP project.

## Step 1: Clone the Repository
1. First, clone the repository containing the Ingest Data Service code to your local machine.
2. Navigate to the `ingest-data` directory:
   ```bash
   cd ingest-data
   ```

## Step 2: Set Up Google Cloud Project
1. Create a new project in the Google Cloud Console or select an existing one.
2. Authenticate your gcloud CLI with your Google account:
   ```bash
   gcloud auth login
   ```
3. Set the project in your terminal:
   ```bash
   gcloud config set project cozie-471007
   ```
4. Enable the following APIs for your project: `gcloud services enable run.googleapis.com pubsub.googleapis.com`
5. Build and Deploy the Docker image for the Ingest Data Service:
   ```bash
   gcloud builds submit --tag gcr.io/cozie-471007/ingest-service
   gcloud run deploy ingest-service --image gcr.io/cozie-471007/ingest-service --platform managed --region us-central1 --allow-unauthenticated --set-env-vars GCP_PROJECT=cozie-471007,PUBSUB_TOPIC=survey-ingest
    ```
7. Note the URL of the deployed service for future reference.
8. Create a Pub/Sub topic named `survey-ingest`:
   ```bash
   gcloud pubsub topics create survey-ingest
   ```
9. Create a Pub/Sub subscription to the topic:
   ```bash
   gcloud pubsub subscriptions create survey-ingest-sub --topic=survey-ingest
   ```

## Test the Deployment

### Test the Pub/Sub Topic
You can test the Pub/Sub topic by publishing a message to it.
Use the following command to publish a test message:
```bash
gcloud pubsub topics publish survey-ingest --message '{"test": "message"}'
```

Then, you can pull the message from the subscription to verify it was received:
```bash
gcloud pubsub subscriptions pull survey-ingest-sub --auto-ack --limit=1
```

### Test the Ingest Service
After deployment, you can test the service by sending a request to the service URL obtained in the previous step.
You can use `curl` or any HTTP client to send a test request.
Remember to replace `INGEST_URL` with the actual URL of your deployed service.

```bash
curl -X POST https://ingest-service-375872472375.us-central1.run.app/ingest \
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