#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
project=earthwatch-61f71
account=contact.growzy@gmail.com
region=asia-south1
service=earthwatch-core
identity="$service@$project.iam.gserviceaccount.com"
secret=earthwatch-core-google-api-key
cloud() { gcloud --account="$account" --project="$project" --quiet "$@"; }

cloud services enable run.googleapis.com cloudbuild.googleapis.com artifactregistry.googleapis.com secretmanager.googleapis.com iam.googleapis.com
cloud iam service-accounts describe "$identity" >/dev/null 2>&1 ||
  cloud iam service-accounts create "$service"

# Seed only once. Never put the key in command arguments or the build context.
cloud secrets describe "$secret" >/dev/null 2>&1 ||
  cloud secrets create "$secret" --replication-policy=automatic
version=$(cloud secrets versions list "$secret" --filter='state=ENABLED' --sort-by='~createTime' --limit=1 --format='value(name.basename())')
if [[ -z $version ]]; then
  uv run --no-project --with python-dotenv==1.2.4 python -c '
import os, sys
from dotenv import dotenv_values
key = os.getenv("GOOGLE_API_KEY") or dotenv_values(".env").get("GOOGLE_API_KEY")
if not key:
    sys.exit("Missing GOOGLE_API_KEY")
sys.stdout.write(key)
' | cloud secrets versions add "$secret" --data-file=- --format='value(name.basename())' > /dev/null
  version=$(cloud secrets versions describe latest --secret="$secret" --format='value(name.basename())')
fi
cloud secrets add-iam-policy-binding "$secret" --member="serviceAccount:$identity" --role=roles/secretmanager.secretAccessor >/dev/null

stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp Dockerfile .dockerignore pyproject.toml uv.lock "$stage/"
find src -type f \( -name '*.py' -o -name '*.geojson' \) -exec cp --parents {} "$stage/" \;
cloud run deploy "$service" --region="$region" --source="$stage" \
  --service-account="$identity" --set-secrets="GOOGLE_API_KEY=$secret:$version" \
  --set-env-vars=INDIA_ONLY=true --no-allow-unauthenticated \
  --min=0 --max-instances=1 --cpu=1 --memory=2Gi --concurrency=4 --timeout=900 --cpu-throttling
url=$(cloud run services describe "$service" --region="$region" --format='value(status.url)')
echo "$url"
cloud auth print-identity-token | sed 's/^/Authorization: Bearer /' |
  curl -fsS --retry 3 -H @- "$url/openapi.json" | grep -Fq '"title":"EarthWatch"'
