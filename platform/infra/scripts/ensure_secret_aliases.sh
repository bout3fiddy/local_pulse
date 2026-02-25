#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: ./platform/infra/scripts/ensure_secret_aliases.sh [options]

Ensure a Secret Manager version alias exists for secrets in a project.

This is primarily used to avoid Cloud Run deployments referencing `secret:latest`
(mutable), by pinning production to a stable alias like `prod`.

Options:
  --project <id>         GCP project id (default: from platform/infra/environments/prod/terraform.tfvars or gcloud config)
  --alias <name>         Alias to set (default: prod)
  --secrets <csv>        Comma-separated secret names to process (default: all secrets in project)
  --dry-run              Print actions without applying updates
  -h, --help             Show this help

Examples:
  ./platform/infra/scripts/ensure_secret_aliases.sh
  ./platform/infra/scripts/ensure_secret_aliases.sh --alias prod
  ./platform/infra/scripts/ensure_secret_aliases.sh --secrets "SUPABASE_URL,SUPABASE_DATABASE_URL"

Notes:
- This script never accesses or prints secret payloads.
- It sets the alias to the most recent ENABLED version for each secret.
EOF
}

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(git -C "${SCRIPT_DIR}" rev-parse --show-toplevel)"

PROJECT_ID="${PROJECT_ID:-}"
ALIAS_NAME="prod"
SECRETS_CSV=""
DRY_RUN=0

read_tfvar_string() {
  local file="$1"
  local key="$2"
  if [ ! -f "$file" ]; then
    return 0
  fi
  sed -nE "s/^[[:space:]]*${key}[[:space:]]*=[[:space:]]*\"([^\"]*)\"[[:space:]]*$/\\1/p" "$file" | tail -n 1
}

while [ $# -gt 0 ]; do
  case "$1" in
    --project)
      PROJECT_ID="$2"
      shift 2
      ;;
    --alias)
      ALIAS_NAME="$2"
      shift 2
      ;;
    --secrets)
      SECRETS_CSV="$2"
      shift 2
      ;;
    --dry-run)
      DRY_RUN=1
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

if [ -z "${PROJECT_ID}" ]; then
  PROJECT_ID="$(read_tfvar_string "${ROOT_DIR}/platform/infra/environments/prod/terraform.tfvars" "project_id")"
fi
if [ -z "${PROJECT_ID}" ]; then
  PROJECT_ID="$(gcloud config get-value project 2>/dev/null || true)"
fi
if [ -z "${PROJECT_ID}" ] || [ "${PROJECT_ID}" = "(unset)" ]; then
  echo "Missing project id. Pass --project or set platform/infra/environments/prod/terraform.tfvars project_id." >&2
  exit 1
fi

if [ -n "${SECRETS_CSV}" ]; then
  IFS=',' read -r -a secrets <<<"${SECRETS_CSV}"
else
  secrets=()
  while IFS= read -r name; do
    if [ -n "${name}" ]; then
      secrets+=("${name}")
    fi
  done < <(gcloud secrets list --project "${PROJECT_ID}" --format='value(name)' | sort)
fi

if [ "${#secrets[@]}" -eq 0 ]; then
  echo "No secrets found in project ${PROJECT_ID}." >&2
  exit 1
fi

echo "Ensuring secret alias '${ALIAS_NAME}' in project ${PROJECT_ID}..."

updated=0
skipped=0
missing_versions=0

for secret in "${secrets[@]}"; do
  # Pick the newest ENABLED version (avoid aliasing to a disabled/destroyed version).
  version_path="$(gcloud secrets versions list "${secret}" \
    --project "${PROJECT_ID}" \
    --filter="state=ENABLED" \
    --sort-by="~createTime" \
    --limit=1 \
    --format="value(name)" 2>/dev/null || true)"

  if [ -z "${version_path}" ]; then
    echo "⚠️  ${secret}: no ENABLED versions; skipping."
    missing_versions=$((missing_versions + 1))
    continue
  fi

  version_id="${version_path##*/}"

  if [ "${DRY_RUN}" = "1" ]; then
    echo "[dry-run] gcloud secrets update ${secret} --update-version-aliases ${ALIAS_NAME}=${version_id}"
    updated=$((updated + 1))
    continue
  fi

  # Set/overwrite alias -> version mapping.
  gcloud secrets update "${secret}" \
    --project "${PROJECT_ID}" \
    --update-version-aliases "${ALIAS_NAME}=${version_id}" >/dev/null

  echo "✅ ${secret}: ${ALIAS_NAME} -> ${version_id}"
  updated=$((updated + 1))
done

echo ""
echo "Alias ensure completed."
echo "  alias: ${ALIAS_NAME}"
echo "  project: ${PROJECT_ID}"
echo "  updated: ${updated}"
echo "  skipped (no enabled versions): ${missing_versions}"
