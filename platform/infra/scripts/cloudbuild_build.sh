#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: ./platform/infra/scripts/cloudbuild_build.sh --image-tag <tag> --services <csv> [options]

Build/push container images via Cloud Build (amd64) using platform/infra/deploy/cloudbuild.yaml.

Services (csv):
  base,frontend,enrichment,admin

Options:
  --project <id>   GCP project id (default: gcloud config project)
  --region <r>     Artifact Registry region (default: gcloud run/region)
  --base-input-hash <hash>  Optional short hash used to tag base image variants
  --service-account <email>  Service account to run the build as (default: $CLOUDBUILD_SERVICE_ACCOUNT)
  -h, --help       Show help
EOF
}

IMAGE_TAG=""
SERVICES=""
PROJECT_ID="${PROJECT_ID:-}"
REGION="${REGION:-}"
SERVICE_ACCOUNT="${CLOUDBUILD_SERVICE_ACCOUNT:-}"
BASE_INPUT_HASH="${BASE_INPUT_HASH:-manual}"

while [ $# -gt 0 ]; do
  case "$1" in
    --image-tag)
      IMAGE_TAG="$2"
      shift 2
      ;;
    --services)
      SERVICES="$2"
      shift 2
      ;;
    --project)
      PROJECT_ID="$2"
      shift 2
      ;;
    --region)
      REGION="$2"
      shift 2
      ;;
    --service-account)
      SERVICE_ACCOUNT="$2"
      shift 2
      ;;
    --base-input-hash)
      BASE_INPUT_HASH="$2"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Unknown option: $1" >&2
      usage
      exit 1
      ;;
  esac
done

if [ -z "${IMAGE_TAG}" ] || [ -z "${SERVICES}" ]; then
  usage
  exit 1
fi

if [ -z "${PROJECT_ID}" ]; then
  PROJECT_ID="$(gcloud config get-value project 2>/dev/null || true)"
fi
if [ -z "${REGION}" ]; then
  REGION="$(gcloud config get-value run/region 2>/dev/null || true)"
fi
if [ -z "${PROJECT_ID}" ] || [ "${PROJECT_ID}" = "(unset)" ]; then
  echo "Missing project id (pass --project or set gcloud project)." >&2
  exit 1
fi
if [ -z "${REGION}" ] || [ "${REGION}" = "(unset)" ]; then
  echo "Missing region (pass --region or set gcloud run/region)." >&2
  exit 1
fi

ROOT_DIR="$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)"
CONFIG="${ROOT_DIR}/platform/infra/deploy/cloudbuild.yaml"
IGNORE_FILE="${ROOT_DIR}/platform/infra/deploy/cloudbuild.gcloudignore"
if [ ! -f "${CONFIG}" ]; then
  echo "Missing cloudbuild config: ${CONFIG}" >&2
  exit 1
fi
if [ ! -f "${IGNORE_FILE}" ]; then
  echo "Missing Cloud Build ignore file: ${IGNORE_FILE}" >&2
  exit 1
fi

if [ -z "${SERVICE_ACCOUNT}" ]; then
  SERVICE_ACCOUNT="cloudbuild-runner@${PROJECT_ID}.iam.gserviceaccount.com"
fi

# Newer gcloud requires a full resource name here, not just an email.
SERVICE_ACCOUNT_RESOURCE="${SERVICE_ACCOUNT}"
if [[ "${SERVICE_ACCOUNT_RESOURCE}" != projects/* ]]; then
  SERVICE_ACCOUNT_RESOURCE="projects/${PROJECT_ID}/serviceAccounts/${SERVICE_ACCOUNT_RESOURCE}"
fi

echo "Cloud Build: building services [${SERVICES}] with tag [${IMAGE_TAG}] (project=${PROJECT_ID} region=${REGION} service_account=${SERVICE_ACCOUNT_RESOURCE})"

# Cloud Build substitutions use a dict-style flag. To allow commas in values
# (our _SERVICES csv), use gcloud's "alternate delimiter" escaping:
#   ^<DELIM>^<key>=<value><DELIM><key>=<value>
# Here we choose ':' as the delimiter so commas can appear inside values.
SUBS="^:^_PROJECT_ID=${PROJECT_ID}:_REGION=${REGION}:_IMAGE_TAG=${IMAGE_TAG}:_SERVICES=${SERVICES}:_BASE_INPUT_HASH=${BASE_INPUT_HASH}"

gcloud builds submit "${ROOT_DIR}" \
  --project "${PROJECT_ID}" \
  --config "${CONFIG}" \
  --ignore-file "${IGNORE_FILE}" \
  --substitutions="${SUBS}" \
  --service-account "${SERVICE_ACCOUNT_RESOURCE}"
