# Create dataset
This code creates a BigQuery dataset and a partitioned table for storing survey data.

## Clone the repository and navigate to the storage directory
1. First, clone the repository containing the storage code to your local machine.
2. Navigate to the `storage` directory:
   ```bash
    cd storage
    ```
   
## Create the BigQuery dataset and table

```bash
gcloud config set project cozie-471007

bq --location=australia-southeast1 mk -d --description "Survey data dataset" cozie-471007:survey_data
```

Create the table with a schema defined in `schema.json`:
```bash
bq mk --table --time_partitioning_field time --description "Survey data table with nested answers" survey_data.surveys ./schema.json
```

## Test that it works
