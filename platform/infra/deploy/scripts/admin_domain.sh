#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/config.sh"

if [ "${ALLOW_IMPERATIVE_INFRA:-0}" != "1" ]; then
  echo "❌ Deprecated: admin domain mapping is managed by Terraform."
  echo "Run: ./platform/infra/scripts/tf.sh <env> apply"
  echo "Set ALLOW_IMPERATIVE_INFRA=1 only for emergency legacy workflows."
  exit 1
fi

ADMIN_DOMAIN="${ADMIN_DOMAIN:-admin.localpulse.nl}"
ADMIN_SERVICE="${ADMIN_ANALYTICS_SERVICE}"
REGION_TO_USE="${REGION}"

GCLOUD_DOMAIN_CMD=()
GCLOUD_DOMAIN_REGION_FLAGS=()
if gcloud beta run domain-mappings create --help >/dev/null 2>&1; then
  GCLOUD_DOMAIN_CMD=(gcloud beta run domain-mappings)
  GCLOUD_DOMAIN_REGION_FLAGS=(--region "${REGION_TO_USE}")
else
  GCLOUD_DOMAIN_CMD=(gcloud run domain-mappings)
  echo "Warning: gcloud beta run domain-mappings not available."
  echo "Cloud Run (fully managed) domain mapping requires the beta command."
  echo "Install with: gcloud components install beta"
fi

mapping_exists() {
  "${GCLOUD_DOMAIN_CMD[@]}" describe "${ADMIN_DOMAIN}" \
    "${GCLOUD_DOMAIN_REGION_FLAGS[@]}" \
    --project "${PROJECT_ID}" >/dev/null 2>&1
}

current_route() {
  "${GCLOUD_DOMAIN_CMD[@]}" describe "${ADMIN_DOMAIN}" \
    "${GCLOUD_DOMAIN_REGION_FLAGS[@]}" \
    --project "${PROJECT_ID}" \
    --format="value(spec.routeName)" 2>/dev/null || true
}

print_dns_records() {
  local records_json
  records_json=$("${GCLOUD_DOMAIN_CMD[@]}" describe "${ADMIN_DOMAIN}" \
    "${GCLOUD_DOMAIN_REGION_FLAGS[@]}" \
    --project "${PROJECT_ID}" \
    --format="json(status.resourceRecords)" 2>/dev/null || true)

  if [ -z "${records_json}" ] || [ "${records_json}" = "null" ]; then
    echo "No DNS records available yet. Re-run this script in a few minutes."
    return 0
  fi

  python3 - <<'PY' "${records_json}"
import json
import sys

raw = sys.argv[1]
try:
    records = json.loads(raw)
except json.JSONDecodeError:
    print("Failed to parse DNS records.")
    sys.exit(0)

if not records:
    print("No DNS records available yet. Re-run this script in a few minutes.")
    sys.exit(0)

print("Required DNS records:")
for record in records:
    name = record.get("name", "<unknown>")
    rtype = record.get("rrtype", "<unknown>")
    rrdata = record.get("rrdata", "<unknown>")
    print(f"- {name} {rtype} {rrdata}")
PY
}

echo "Ensuring Cloud Run domain mapping for ${ADMIN_DOMAIN} -> ${ADMIN_SERVICE}..."

if mapping_exists; then
  existing_route=$(current_route)
  if [ "${existing_route}" != "${ADMIN_SERVICE}" ]; then
    echo "ERROR: Domain mapping exists but routes to '${existing_route}'."
    echo "Set FORCE_UPDATE=1 to replace it, or update manually."
    if [ "${FORCE_UPDATE:-}" = "1" ]; then
      echo "Replacing domain mapping for ${ADMIN_DOMAIN}..."
      "${GCLOUD_DOMAIN_CMD[@]}" delete "${ADMIN_DOMAIN}" \
        "${GCLOUD_DOMAIN_REGION_FLAGS[@]}" \
        --project "${PROJECT_ID}" \
        --quiet
    else
      exit 1
    fi
  else
    echo "OK: Domain mapping already exists."
  fi
fi

if ! mapping_exists; then
  echo "Creating domain mapping..."
  "${GCLOUD_DOMAIN_CMD[@]}" create \
    --service "${ADMIN_SERVICE}" \
    --domain "${ADMIN_DOMAIN}" \
    "${GCLOUD_DOMAIN_REGION_FLAGS[@]}" \
    --project "${PROJECT_ID}"
fi

echo ""
print_dns_records

if command -v dig >/dev/null 2>&1; then
  echo ""
  echo "Current DNS (dig +short ${ADMIN_DOMAIN}):"
  dig +short "${ADMIN_DOMAIN}" || true
fi

echo ""
echo "If DNS doesn't match the required record(s), update it in Porkbun."
