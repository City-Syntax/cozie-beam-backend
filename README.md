# Cozie backend for Apple and Google integration
This repository contains the backend services for the Cozie application.
It includes services for data ingestion, processing, and storage, specifically designed to handle data from Cozie Apple.

The backend is built using Google Cloud Platform services, including Cloud Run, Pub/Sub, and BigQuery.

## Assumptions
We assume that the schema for the data sent from Cozie Apple is as follows:
```json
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
         "ws_timestamp_start":"2022-09-02T05:03:21.066+0800",
         "ws_timestamp_location":"2022-09-02T05:01:22.645+0800",
         "ws_longitude":103.77041753262827,
         "ws_latitude":1.2965471870539595,
         "ws_altitude": 73.4,
         "ws_location_floor":3,
         "ws_location_accuracy_horizontal":5.4,
         "ws_location_accuracy_vertical":2.8,
         "ws_location_acquisition_method":"GPS",
         "ws_location_source_device":"Apple Watch",
         "q_preference_thermal":"No Change",
         "q_preference_noise":"Quieter",
         "q_noise_source":"Appliances",
         "q_headphones":"No",
         "q_preference":"Cooler",
         "transmit_trigger":"watch_survey"
      }
   }
```

## Services
- **Ingest Data Service**: Responsible for ingesting data from various sources and processing it for further use. [Ingest Data Service Documentation](ingest-data/README.md)
- **Process Data Service**: Handles the processing of ingested data and prepares it for storage. [Process Data Service Documentation](process-data/README.md)
- **Store Data Service**: Manages the storage of processed data into BigQuery. [Store Data Service Documentation](storage/README
.md)

## Testing
```bash
bq query 'SELECT time, measurement, tags, fields FROM survey_data.surveys ORDER BY time DESC LIMIT 5'
```