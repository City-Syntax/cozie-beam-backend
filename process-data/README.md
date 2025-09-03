# Deployment Instructions for Process Data Service

This document provides step-by-step instructions to deploy the Process Data Service for the Cozie Apple Google Backend project.
The service is responsible for processing data ingested from the Pub/Sub topic and storing it in BigQuery.

## Prerequisites
Before starting the deployment, ensure you have the following prerequisites in place:
- A Google Cloud Platform (GCP) account with necessary permissions.
- Google Cloud SDK installed and configured on your local machine.
- Billing enabled for your GCP project.
- A Pub/Sub topic named `survey-ingest` and a subscription to it.
- A BigQuery dataset and table for storing processed data.

## Deployment Steps
1. CLone the repository containing the Process Data Service code to your local machine.
2. Authenticate your gcloud CLI with your Google account:
   ```bash
   gcloud auth login
   ```
3. Set the project in your terminal:
   ```bash
   gcloud config set project cozie-471007
   ```
4. Build the Docker image for the Process Data Service:
   ```bash
   gcloud builds submit --tag gcr.io/cozie-471007/processor-service
   ```
5. Deploy the service to Cloud Run:
   ```bash
    gcloud run deploy processor-service --image gcr.io/cozie-471007/processor-service --platform managed --region australia-southeast1 --no-allow-unauthenticated --set-env-vars BQ_DATASET=survey_data,BQ_TABLE=surveys
    ```