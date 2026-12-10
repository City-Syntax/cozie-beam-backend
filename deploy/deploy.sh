#!/usr/bin/env bash
# Deploy the Cozie backend to Google Cloud. Safe to re-run: existing resources are kept.
#
#   bash deploy/deploy.sh            # everything
#   bash deploy/deploy.sh services   # only rebuild and redeploy the four Cloud Run services
#
# Needs: gcloud and bq signed in as a project owner; keys in local/keys.json.
#   Project already deployed: python deploy/fetch_keys.py   (copies the live keys from Secret Manager)
#   Brand-new project:        python deploy/make_keys.py    (makes fresh keys)
# Changing a live key breaks every participant's setup link, so this script refuses
# to unless you run it with ROTATE_KEYS=1.
set -euo pipefail

PROJECT="${PROJECT:-citysyntax-research1}"
REGION="${REGION:-asia-southeast1}"
DATASET="${DATASET:-survey_data}"
TABLE="${TABLE:-surveys}"
DISPLAY_TZ="${DISPLAY_TZ:-Asia/Singapore}"   # time zone of the times on the app's Data tab
TOPIC=survey-ingest
DEAD_TOPIC=survey-ingest-dead

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
KEYS="$ROOT/local/keys.json"
if [ -n "${GCLOUD_BIN:-}" ]; then BIN="$GCLOUD_BIN"
elif command -v gcloud >/dev/null 2>&1; then BIN="$(dirname "$(command -v gcloud)")"
else BIN="/c/Program Files (x86)/Google/Cloud SDK/google-cloud-sdk/bin"; fi  # Windows default install
PY="${PYTHON:-$(command -v python3 || command -v python)}"
gc() { "$BIN/gcloud" "$@" --project="$PROJECT" --quiet; }
bqc() { "$BIN/bq" ${CLOUDSDK_CORE_CUSTOM_CA_CERTS_FILE:+--ca_certificates_file="$CLOUDSDK_CORE_CUSTOM_CA_CERTS_FILE"} --project_id="$PROJECT" "$@" 2> >(grep -v -E "RequestsDependencyWarning|warnings.warn" >&2); }
say() { printf '\n== %s\n' "$*"; }

NUMBER="$(gc projects describe "$PROJECT" --format='value(projectNumber)')"
SA() { echo "$1@$PROJECT.iam.gserviceaccount.com"; }
PUBSUB_AGENT="service-$NUMBER@gcp-sa-pubsub.iam.gserviceaccount.com"

[ -f "$KEYS" ] || { echo "Missing $KEYS - run: python deploy/fetch_keys.py (or make_keys.py for a new project)" >&2; exit 1; }
key() { "$PY" -c "import json,sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])" "$KEYS" "$1"; }

secret() {  # secret NAME VALUE  - create, or add a version if the value changed
  local name="$1" value="$2" current
  if gc secrets describe "$name" >/dev/null 2>&1; then
    current="$(gc secrets versions access latest --secret="$name" 2>/dev/null || true)"
    if [ "$current" != "$value" ]; then
      if [ "${ROTATE_KEYS:-0}" != 1 ]; then
        echo "Your local/keys.json differs from the live secret $name." >&2
        echo "Run python deploy/fetch_keys.py to use the live keys, or ROTATE_KEYS=1 to replace them" >&2
        echo "(replacing breaks every participant's existing setup link)." >&2
        exit 1
      fi
      printf '%s' "$value" | gc secrets versions add "$name" --data-file=- >/dev/null
    fi
  else
    printf '%s' "$value" | gc secrets create "$name" --replication-policy=user-managed \
      --locations="$REGION" --data-file=- >/dev/null
  fi
}

deploy_service() {  # deploy_service NAME DIR SA AUTH EXTRA...
  local name="$1" dir="$2" sa="$3" auth="$4"; shift 4
  say "Deploying $name"
  gc run deploy "$name" --source="$ROOT/$dir" --region="$REGION" \
    --service-account="$(SA "$sa")" --build-service-account="projects/$PROJECT/serviceAccounts/$(SA cozie-build)" \
    "$auth" --cpu=1 --memory=512Mi --min-instances=0 --max-instances=5 --concurrency=40 \
    --timeout=120 "$@"
}

services() {
  deploy_service cozie-ingest ingest-data cozie-ingest --allow-unauthenticated \
    --set-env-vars="GCP_PROJECT=$PROJECT,PUBSUB_TOPIC=$TOPIC" \
    --set-secrets="INGEST_API_KEYS=cozie-ingest-keys:latest"
  deploy_service cozie-process process-data cozie-process --no-allow-unauthenticated \
    --set-env-vars="BQ_DATASET=$DATASET,BQ_TABLE=$TABLE"
  deploy_service cozie-app-read app-read cozie-read --allow-unauthenticated \
    --set-env-vars="BQ_DATASET=$DATASET,BQ_TABLE=$TABLE,DISPLAY_TZ=$DISPLAY_TZ" \
    --set-secrets="READ_API_KEYS=cozie-read-keys:latest"
  deploy_service cozie-download download-data cozie-read --allow-unauthenticated \
    --set-env-vars="GCP_PROJECT=$PROJECT,BQ_DATASET=$DATASET,BQ_TABLE=$TABLE" \
    --set-secrets="DOWNLOAD_API_KEYS_JSON=cozie-download-keys:latest"
}

if [ "${1:-all}" = services ]; then services; exit 0; fi

say "Enabling APIs"
gc services enable run.googleapis.com pubsub.googleapis.com bigquery.googleapis.com \
  cloudbuild.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com \
  iam.googleapis.com
"$BIN/gcloud" beta services identity create --service=pubsub.googleapis.com --project="$PROJECT" --quiet >/dev/null 2>&1 || true

say "Service accounts"
for a in cozie-ingest:"Cozie ingest" cozie-process:"Cozie process" cozie-read:"Cozie read and download" \
         cozie-push:"Cozie Pub/Sub push" cozie-build:"Cozie Cloud Build"; do
  id="${a%%:*}"; name="${a#*:}"
  gc iam service-accounts describe "$(SA "$id")" >/dev/null 2>&1 || \
    gc iam service-accounts create "$id" --display-name="$name"
done
# Build account: write images, logs and read the uploaded source.
for role in roles/cloudbuild.builds.builder roles/logging.logWriter roles/artifactregistry.writer roles/storage.objectViewer; do
  gc projects add-iam-policy-binding "$PROJECT" --member="serviceAccount:$(SA cozie-build)" --role="$role" --condition=None >/dev/null
done
# Read/download account runs BigQuery query jobs.
gc projects add-iam-policy-binding "$PROJECT" --member="serviceAccount:$(SA cozie-read)" \
  --role=roles/bigquery.jobUser --condition=None >/dev/null
# Deployer (you) must be able to act as the runtime and build accounts - owners already can.

say "BigQuery dataset and table ($REGION)"
bqc show "$PROJECT:$DATASET" >/dev/null 2>&1 || \
  bqc --location="$REGION" mk --dataset --description "Cozie survey and health data" "$PROJECT:$DATASET"
bqc show "$PROJECT:$DATASET.$TABLE" >/dev/null 2>&1 || \
  bqc mk --table --time_partitioning_field time --time_partitioning_type DAY \
    --clustering_fields experiment_id,participant_id \
    --description "Cozie uploads: one row per record" \
    "$PROJECT:$DATASET.$TABLE" "$ROOT/storage/schema.json"
"$PY" - "$PROJECT" "$DATASET" "$(SA cozie-process)" "$(SA cozie-read)" > "$ROOT/local/dataset_acl.sql" <<'EOF'
import sys
p, d, w, r = sys.argv[1:]
print(f"GRANT `roles/bigquery.dataEditor` ON SCHEMA `{p}.{d}` TO \"serviceAccount:{w}\";")
print(f"GRANT `roles/bigquery.dataViewer` ON SCHEMA `{p}.{d}` TO \"serviceAccount:{r}\";")
EOF
bqc query --use_legacy_sql=false --location="$REGION" < "$ROOT/local/dataset_acl.sql" >/dev/null

say "Secrets"
secret cozie-ingest-keys "$(key ingest)"
secret cozie-read-keys "$(key read)"
secret cozie-download-keys "$(key download_json)"
for pair in cozie-ingest-keys:cozie-ingest cozie-read-keys:cozie-read cozie-download-keys:cozie-read; do
  gc secrets add-iam-policy-binding "${pair%%:*}" --member="serviceAccount:$(SA "${pair#*:}")" \
    --role=roles/secretmanager.secretAccessor >/dev/null
done

say "Pub/Sub topics"
gc pubsub topics describe "$TOPIC" >/dev/null 2>&1 || gc pubsub topics create "$TOPIC" --message-storage-policy-allowed-regions="$REGION"
gc pubsub topics describe "$DEAD_TOPIC" >/dev/null 2>&1 || gc pubsub topics create "$DEAD_TOPIC" --message-storage-policy-allowed-regions="$REGION"
gc pubsub topics add-iam-policy-binding "$TOPIC" --member="serviceAccount:$(SA cozie-ingest)" --role=roles/pubsub.publisher >/dev/null
# Keep dead letters for inspection (7 days).
gc pubsub subscriptions describe survey-ingest-dead-hold >/dev/null 2>&1 || \
  gc pubsub subscriptions create survey-ingest-dead-hold --topic="$DEAD_TOPIC" --message-retention-duration=7d

services

say "Push subscription"
PROCESS_URL="$(gc run services describe cozie-process --region="$REGION" --format='value(status.url)')"
gc run services add-iam-policy-binding cozie-process --region="$REGION" \
  --member="serviceAccount:$(SA cozie-push)" --role=roles/run.invoker >/dev/null
gc iam service-accounts add-iam-policy-binding "$(SA cozie-push)" \
  --member="serviceAccount:$PUBSUB_AGENT" --role=roles/iam.serviceAccountTokenCreator >/dev/null
SUB_ARGS=(--push-endpoint="$PROCESS_URL/" --push-auth-service-account="$(SA cozie-push)"
  --ack-deadline=60 --min-retry-delay=10s --max-retry-delay=600s
  --dead-letter-topic="$DEAD_TOPIC" --max-delivery-attempts=10 --message-retention-duration=7d)
if gc pubsub subscriptions describe survey-processor-sub >/dev/null 2>&1; then
  gc pubsub subscriptions update survey-processor-sub "${SUB_ARGS[@]}"
else
  gc pubsub subscriptions create survey-processor-sub --topic="$TOPIC" "${SUB_ARGS[@]}"
fi
gc pubsub topics add-iam-policy-binding "$DEAD_TOPIC" --member="serviceAccount:$PUBSUB_AGENT" --role=roles/pubsub.publisher >/dev/null
gc pubsub subscriptions add-iam-policy-binding survey-processor-sub --member="serviceAccount:$PUBSUB_AGENT" --role=roles/pubsub.subscriber >/dev/null

say "Service URLs"
for s in cozie-ingest cozie-app-read cozie-download cozie-process; do
  printf '%-16s %s\n' "$s" "$(gc run services describe "$s" --region="$REGION" --format='value(status.url)')"
done
