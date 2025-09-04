# Cozie Backend for Apple and Google Integration

This repository contains backend services for the Cozie application, focused on data ingestion, processing, and storage for Cozie Apple and Google integrations.

## Architecture Overview
The backend uses Google Cloud Platform services:
- **Cloud Run**: Hosts stateless microservices.
- **Pub/Sub**: Handles asynchronous messaging between services.
- **BigQuery**: Stores processed survey data.

A high-level flow:
1. Data is sent from Cozie Apple/Google devices.
2. Data is processed by backend services.
3. Processed data is stored in BigQuery for analysis.

Pros:
- Scalable and serverless architecture.
- Modular services for easy maintenance.
- Efficient data processing and storage.
- Cost-effective with pay-as-you-go pricing.
- Secure with Google Cloud's built-in security features.
- Custom regions for data residency compliance.

## Data Schema Assumption
We assume the schema for Cozie Apple data is as follows:
```python
{
    "time":"2022-09-01T07:02:51.578+0800",  # this is a required field
    "measurement":"dev",  # this is a required field
    "tags":{
        "id_participant":"dev01",  # this is a required field
        "id_password":"5DAC30B6E86",
        # ... additional tags ...
    },
    "fields":{
        "ws_survey_count":3,
        "ws_timestamp_start":"2022-09-02T05:03:21.066+0800",
        "ws_timestamp_location":"2022-09-02T05:01:22.645+0800",
        "ws_longitude":103.77041753262827,
        # ... additional fields ...
    }
}
```

## Services
- **Ingest Data Service**: Receives incoming data and publishes it to Pub/Sub. [Ingest Data Service Documentation](ingest-data/README.md)
- **Process Data Service**: Handles messages from Pub/Sub and prepares it for storage. [Process Data Service Documentation](process-data/README.md)
- **Store Data Service**: Create BigQuery database and table. [Store Data Service Documentation](storage/README.md)

## Deployment Instructions

### Prerequisites
- [Google Cloud account](https://cloud.google.com/)
- `gcloud` [CLI](https://cloud.google.com/apis/docs/cloud-client-libraries) installed and authenticated
- [Project](https://developers.google.com/workspace/guides/create-project) created in Google Cloud Console

This guide will walk you through creating and deploying the backend services.
Which includes setting up Cloud Run services, Pub/Sub topics, and BigQuery datasets.

### Step-by-Step Deployment

1. **Clone the repository**
   ```bash
   git clone https://github.com/your-org/cozie-apple-google-backend.git
   cd cozie-apple-google-backend
   ```

2. **Set your Google Cloud project**
   ```bash
   gloud auth login  # Authenticate with your Google account
   gcloud components update --quiet  # Ensure gcloud is up to date
   gcloud config set project YOUR_PROJECT_ID  # Replace with your project ID
   gcloud services enable run.googleapis.com pubsub.googleapis.com bigquery.googleapis.com
   ```

3. **Build and deploy Cloud Run services**
   - Navigate to the README.md files in each service directory (`ingest-data`, `process-data`, `storage`) and follow the build and deploy instructions provided there.
   - We recommend deploying the services in the following order:
     1. Storage Service (to create BigQuery dataset and table)
     2. Ingest Data Service
     3. Process Data Service

## Usage Examples

1. In the Cozie iPhone app, configure the backend URL to point to your deployed Ingest Data Service.
2. Data will be sent from the app to the Ingest Data Service, processed, and stored in BigQuery.
3. You can query the data in BigQuery using the `query.py` script in the `storage` directory or directly via the BigQuery console.

## Contribution & Support

- To contribute, please fork the repository and submit a pull request.
- For issues or feature requests, create an [Issue](https://github.com/cozie-app/cozie-apple-google-backend/issues) or start a [Discussion](https://github.com/cozie-app/cozie-apple-google-backend/discussions).
- For questions, use GitHub Discussions or contact maintainers via Issues.

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.
