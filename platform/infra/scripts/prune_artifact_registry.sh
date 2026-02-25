#!/usr/bin/env bash
set -euo pipefail

PROJECT_ID="${PROJECT_ID:-}"
LOCATION="${LOCATION:-}"
REPO_NAME="${AR_REPO:-localpulse}"
KEEP_COUNT="${KEEP_COUNT:-10}"
DRY_RUN="${DRY_RUN:-0}"
PROTECTED_TAG_PREFIXES="${PROTECTED_TAG_PREFIXES:-buildcache,python-}"
PROTECT_ACTIVE_CLOUD_RUN="${PROTECT_ACTIVE_CLOUD_RUN:-1}"

usage() {
  cat <<'EOM'
Usage: prune_artifact_registry.sh [options]

Options:
  --project <id>      GCP project (default: active gcloud project)
  --location <region> Artifact Registry location (default: gcloud run/region)
  --repo <name>       Artifact Registry repository (default: localpulse)
  --keep-count <n>    Versions to keep per package (default: 10)
  --dry-run           Print deletions without deleting
  --protected-tags <csv> Comma-separated tag prefixes to never delete
  --no-protect-active-cloud-run Disable automatic protection for tags used by active Cloud Run services
  -h, --help          Show help
EOM
}

while [ $# -gt 0 ]; do
  case "$1" in
    --project)
      PROJECT_ID="$2"
      shift 2
      ;;
    --location|--region)
      LOCATION="$2"
      shift 2
      ;;
    --repo)
      REPO_NAME="$2"
      shift 2
      ;;
    --keep-count)
      KEEP_COUNT="$2"
      shift 2
      ;;
    --dry-run)
      DRY_RUN="1"
      shift
      ;;
    --protected-tags)
      PROTECTED_TAG_PREFIXES="$2"
      shift 2
      ;;
    --no-protect-active-cloud-run)
      PROTECT_ACTIVE_CLOUD_RUN="0"
      shift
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

if ! [[ "${KEEP_COUNT}" =~ ^[0-9]+$ ]] || [ "${KEEP_COUNT}" -lt 1 ]; then
  echo "--keep-count must be a positive integer." >&2
  exit 1
fi

if [ -z "${PROJECT_ID}" ]; then
  PROJECT_ID="$(gcloud config get-value project 2>/dev/null || true)"
fi
if [ -z "${LOCATION}" ]; then
  LOCATION="$(gcloud config get-value run/region 2>/dev/null || true)"
fi

if [ -z "${PROJECT_ID}" ] || [ "${PROJECT_ID}" = "(unset)" ]; then
  echo "Missing project id. Pass --project or set active gcloud project." >&2
  exit 1
fi
if [ -z "${LOCATION}" ] || [ "${LOCATION}" = "(unset)" ]; then
  echo "Missing Artifact Registry location. Pass --location or set gcloud run/region." >&2
  exit 1
fi

IMAGE_PATH="${LOCATION}-docker.pkg.dev/${PROJECT_ID}/${REPO_NAME}"
PROTECTED_TAGS_JSON="$(
  printf '%s' "${PROTECTED_TAG_PREFIXES}" | jq -Rc 'split(",") | map(gsub("^[[:space:]]+|[[:space:]]+$";"")) | map(select(length > 0))'
)"
PROTECTED_ACTIVE_TAGS_JSON="[]"
PROTECTED_ACTIVE_DIGESTS_JSON="[]"
if [ "${PROTECT_ACTIVE_CLOUD_RUN}" = "1" ]; then
  local_active_images_json="$(
    gcloud run services list \
      --project="${PROJECT_ID}" \
      --region="${LOCATION}" \
      --format=json | jq -c '
        [
          .[] as $service
          | (
              $service.spec.template.spec.containers[0].image
              // $service.template.containers[0].image
              // empty
            )
        ]
      '
  )"
  PROTECTED_ACTIVE_TAGS_JSON="$(
    printf '%s' "${local_active_images_json}" | jq -c '
      map(select((contains("@") | not) and (contains(":"))) | split(":")[-1])
      | unique
    '
  )"
  PROTECTED_ACTIVE_DIGESTS_JSON="$(
    printf '%s' "${local_active_images_json}" | jq -c '
      map(select(contains("@sha256:")) | split("@")[-1])
      | unique
    '
  )"
fi
echo "Pruning Artifact Registry versions in ${IMAGE_PATH} (keep-count=${KEEP_COUNT}, dry-run=${DRY_RUN}, protected-tag-prefixes=${PROTECTED_TAG_PREFIXES}, protect-active-cloud-run=${PROTECT_ACTIVE_CLOUD_RUN})"

IMAGES_JSON="$(
  gcloud artifacts docker images list "${IMAGE_PATH}" \
    --include-tags \
    --format=json
)"

DELETE_REFS=()
while IFS= read -r ref; do
  if [ -n "${ref}" ]; then
    DELETE_REFS+=("${ref}")
  fi
done < <(
  printf '%s' "${IMAGES_JSON}" | jq -r \
    --argjson keep "${KEEP_COUNT}" \
    --argjson protected "${PROTECTED_TAGS_JSON}" \
    --argjson protected_active_tags "${PROTECTED_ACTIVE_TAGS_JSON}" \
    --argjson protected_active_digests "${PROTECTED_ACTIVE_DIGESTS_JSON}" '
      def has_protected($tags; $prefixes; $exact_tags; $version; $exact_digests):
        (
          [$tags[]? as $tag | ($prefixes | any(. as $prefix | ($tag | startswith($prefix))))]
          | any
        ) or (
          [$tags[]? as $tag | ($exact_tags | index($tag) != null)]
          | any
        ) or (
          $exact_digests | index($version) != null
        );
      sort_by(.package, .updateTime)
      | group_by(.package)[]
      | sort_by(.updateTime)
      | reverse
      | .[$keep:]
      | .[]?
      | select(
          (has_protected((.tags // []); $protected; $protected_active_tags; .version; $protected_active_digests)) | not
        )
      | "\(.package)@\(.version)"
    '
)

if [ "${#DELETE_REFS[@]}" -eq 0 ]; then
  echo "No versions to delete."
  exit 0
fi

echo "Deleting ${#DELETE_REFS[@]} versions..."
for ref in "${DELETE_REFS[@]}"; do
  if [ "${DRY_RUN}" = "1" ]; then
    echo "DRY RUN: gcloud artifacts docker images delete ${ref} --delete-tags --quiet"
    continue
  fi

  gcloud artifacts docker images delete "${ref}" \
    --project="${PROJECT_ID}" \
    --delete-tags \
    --quiet >/dev/null
  echo "Deleted ${ref}"
done

echo "Artifact Registry prune complete."
