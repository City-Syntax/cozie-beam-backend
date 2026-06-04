# Cozie Backend for Apple and Google Integration

This repository contains backend services for the Cozie Apple application, focused on data ingestion, processing, and storage.

## Architecture Overview

The backend uses Google Cloud Platform services:
- **Cloud Run**: Hosts stateless microservices.
- **Pub/Sub**: Handles asynchronous messaging between services.
- **BigQuery**: Stores processed survey data.

A high-level flow:
1. Data is sent from Cozie Apple (both watch and iPhone).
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
        "ws_longitude":103.77041753262827,
        # ... additional fields ...
    }
}
```

## Services
- **Ingest Data Service**: Receives incoming data and publishes it to Pub/Sub. [Ingest Data Service Documentation](ingest-data/README.md)
- **Process Data Service**: Handles messages from Pub/Sub and prepares it for storage. [Process Data Service Documentation](process-data/README.md)
- **Store Data Service**: Create BigQuery database and table. [Store Data Service Documentation](storage/README.md)
- **Download Data Service**: Lets authorized users download stored BigQuery survey data through an API. [Download Data Service Documentation](download-data/README.md)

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
   gcloud auth login  # Authenticate with your Google account
   gcloud components update --quiet  # Ensure gcloud is up to date
   gcloud config set project YOUR_PROJECT_ID  # Replace with your project ID
   gcloud services enable run.googleapis.com pubsub.googleapis.com bigquery.googleapis.com
   ```

3. **Build and deploy Cloud Run services**
   - We recommend deploying the services in the following order:
     1. Storage Service (to create BigQuery dataset and table) - [Storage Service Documentation](storage/README.md)
     2. Ingest Data Service - [Ingest Data Service Documentation](ingest-data/README.md)
     3. Process Data Service - [Process Data Service Documentation](process-data/README.md)
     4. Download Data Service - [Download Data Service Documentation](download-data/README.md)

## Usage Examples

1. In the Cozie iPhone app, configure the backend URL to point to your deployed Ingest Data Service.
2. Data will be sent from the app to the Ingest Data Service, processed, and stored in BigQuery.
3. You can query the data in BigQuery using the `query_data.py` script or directly via the BigQuery console. To query the data you will need to install the dependencies, we are using `uv` to manage the dependencies.
   ```bash
   pip install uv
   uv sync
   ```
4. Authorized users can download stored data through the Download Data Service `/download` endpoint with `start_time`, `end_time`, `experiment_id`, and the `X-API-Key` header.

## Contribution & Support

- To contribute, please fork the repository and submit a pull request.
- For issues or feature requests, create an [Issue](https://github.com/cozie-app/cozie-apple-google-backend/issues) or start a [Discussion](https://github.com/cozie-app/cozie-apple-google-backend/discussions).
- For questions, use GitHub Discussions or contact maintainers via Issues.

## License

This project is licensed under the MIT License. See [LICENSE](LICENSE) for details.
