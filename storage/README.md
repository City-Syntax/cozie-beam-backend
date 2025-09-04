# BigQuery Storage Setup for Cozie Survey Data

This guide walks you through creating a BigQuery dataset and a partitioned table for storing Cozie survey data.

## Prerequisites

- Google Cloud account with billing enabled
- `gcloud` and `bq` CLI tools installed and authenticated
- Project ID (default: `cozie-471007`)
- BigQuery API enabled in your project

## Step 1: Navigate to the Storage Directory

Navigate to the storage directory:

```bash
cd cozie-apple-google-backend/storage
```

## Step 2: Set Your Google Cloud Project - If Not Already Set

Configure your CLI to use the correct project:

```bash
gcloud config set project cozie-471007
```

## Step 3: Create the BigQuery Dataset

Create a dataset named `survey_data` in the `australia-southeast1` region:

> [!NOTE]  
> You can change the region if needed, by changing the `--location` parameter.
> Change the project ID since `cozie-471007` is just an example.
> You can also change the dataset name from `survey_data` to your preferred name.

```bash
bq --location=australia-southeast1 mk -d --description "Survey data dataset" cozie-471007:survey_data
```

## Step 4: Create the Partitioned Table

Create a partitioned table named `surveys` using the schema defined in `schema.json`:

> [!NOTE]
> Ensure `schema.json` is in the current directory. 
> Modify the dataset and table names as needed.
> You can change the table name from `surveys` to your preferred name.
> You can further customize the partitioning field if needed, please refer to the [BigQuery documentation](https://cloud.google.com/bigquery/docs/creating-partitioned-tables).

```bash
bq mk --table --time_partitioning_field time --description "Survey data table with nested answers" survey_data.surveys ./schema.json
```

- The table will be partitioned by the `time` field for efficient querying.

## Step 5: Verify the Setup

Online in the [BigQuery Console](https://console.cloud.google.com/bigquery), navigate to your project and dataset to verify that the `survey_data` dataset and `surveys` table have been created successfully.

## Troubleshooting

- If you encounter permission errors, ensure your account has BigQuery Admin rights.
- If the schema fails, validate `schema.json` for correct field types and structure.
- For any other issues, refer to the [BigQuery documentation](https://cloud.google.com/bigquery/docs).