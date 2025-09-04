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

## Clone the Repository
1. First, clone the repository containing the Process Data Service code to your local machine.
2. Navigate to the `process-data` directory:
   ```bash
   cd process-data
   ```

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
4. Build and deploy the Docker image for the Process Data Service:
   ```bash
   gcloud builds submit --tag gcr.io/cozie-471007/processor-service
    gcloud run deploy processor-service --image gcr.io/cozie-471007/processor-service --platform managed --region australia-southeast1 --no-allow-unauthenticated --set-env-vars BQ_DATASET=survey_data,BQ_TABLE=surveys
    ```
6. Note the URL of the deployed service for future reference.
7. Set up a Pub/Sub subscription to trigger the Cloud Run service:
   ```bash
   # list the service accounts to find the one associated with Cloud Run
    gcloud iam service-accounts list
    # create the subscription with push to Cloud Run
   gcloud pubsub subscriptions create survey-processor-sub --topic=survey-ingest --push-endpoint=https://processor-service-375872472375.australia-southeast1.run.app --push-auth-service-account=375872472375-compute@developer.gserviceaccount.com
    # grant the service account permission to invoke the Cloud Run service
    gcloud run services add-iam-policy-binding processor-service --member=375872472375-compute@developer.gserviceaccount.com --role=roles/run.invoker --region=australia-southeast1
   ```
   Replace `<YOUR_CLOUD_RUN_SERVICE_URL>` with the URL of your deployed Cloud Run service and `<YOUR_SERVICE_ACCOUNT_EMAIL>` with the email of a service account that has permission to invoke the Cloud Run service.
9. Ensure that the service account used has the necessary permissions to write to BigQuery.
10. Test the deployment by publishing a message to the `survey-ingest` Pub/Sub topic and verifying that the data is processed and stored in BigQuery.
11. You can publish a test message using the following command:
    ```bash
    gcloud pubsub topics publish survey-ingest --message '{"test": "message"}'
    ```
12. Verify the data in BigQuery by querying the dataset and table you specified during deployment.