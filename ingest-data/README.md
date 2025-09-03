# Deployment Instructions for Ingest Data Service

This document provides step-by-step instructions to deploy the Ingest Data Service for the Cozie Apple Google Backend project. 
The service is responsible for ingesting data from various sources and processing it for further use.

## Prerequisites
Before starting the deployment, ensure you have the following prerequisites in place:
- A Google Cloud Platform (GCP) account with necessary permissions.
- Google Cloud SDK installed and configured on your local machine.
- Billing enabled for your GCP project.

## Step 1: Clone the Repository
First, clone the repository containing the Ingest Data Service code to your local machine.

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
5. Build the Docker image for the Ingest Data Service:
   ```bash
   gcloud builds submit --tag gcr.io/cozie-471007/ingest-service
   ```
6. Deploy the service to Cloud Run:
   ```bash
    gcloud run deploy ingest-service --image gcr.io/cozie-471007/ingest-service --platform managed --region us-central1 --allow-unauthenticated
    ```