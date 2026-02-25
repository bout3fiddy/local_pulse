#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/config.sh"

if [ "${ALLOW_IMPERATIVE_INFRA:-0}" != "1" ]; then
  echo "❌ Deprecated: HTTPS load balancer infrastructure is managed by Terraform."
  echo "Run: ./platform/infra/scripts/tf.sh <env> apply"
  echo "Set ALLOW_IMPERATIVE_INFRA=1 only for emergency legacy workflows."
  exit 1
fi

DOMAIN="${DOMAIN:-localpulse.nl}"
WWW_DOMAIN="${WWW_DOMAIN:-www.localpulse.nl}"

FRONTEND_NEG="${FRONTEND_NEG:-lp-frontend-neg}"
INGESTION_NEG="${INGESTION_NEG:-lp-ingestion-neg}"
FRONTEND_BACKEND="${FRONTEND_BACKEND:-lp-frontend-backend}"
INGESTION_BACKEND="${INGESTION_BACKEND:-lp-ingestion-backend}"
URL_MAP="${URL_MAP:-lp-url-map}"
SSL_CERT="${SSL_CERT:-lp-cert}"
IP_NAME="${IP_NAME:-lp-lb-ip}"
HTTPS_PROXY="${HTTPS_PROXY:-lp-https-proxy}"
HTTPS_FR="${HTTPS_FR:-lp-https-fr}"


echo "Setting up HTTPS LB with /ingestion/* routing..."

gcloud config set project "$PROJECT_ID" >/dev/null

gcloud services enable compute.googleapis.com >/dev/null

# Serverless NEGs
if ! gcloud compute network-endpoint-groups describe "$FRONTEND_NEG" --region="$REGION" >/dev/null 2>&1; then
  gcloud compute network-endpoint-groups create "$FRONTEND_NEG" \
    --region="$REGION" \
    --network-endpoint-type=serverless \
    --cloud-run-service="$FRONTEND_SERVICE"
fi

if ! gcloud compute network-endpoint-groups describe "$INGESTION_NEG" --region="$REGION" >/dev/null 2>&1; then
  gcloud compute network-endpoint-groups create "$INGESTION_NEG" \
    --region="$REGION" \
    --network-endpoint-type=serverless \
    --cloud-run-service="$INGESTION_SERVICE"
fi

# Backend services
if ! gcloud compute backend-services describe "$FRONTEND_BACKEND" --global >/dev/null 2>&1; then
  gcloud compute backend-services create "$FRONTEND_BACKEND" \
    --global \
    --load-balancing-scheme=EXTERNAL_MANAGED \
    --protocol=HTTP \
    --port-name=http
  gcloud compute backend-services add-backend "$FRONTEND_BACKEND" \
    --global \
    --network-endpoint-group="$FRONTEND_NEG" \
    --network-endpoint-group-region="$REGION"
fi

if ! gcloud compute backend-services describe "$INGESTION_BACKEND" --global >/dev/null 2>&1; then
  gcloud compute backend-services create "$INGESTION_BACKEND" \
    --global \
    --load-balancing-scheme=EXTERNAL_MANAGED \
    --protocol=HTTP \
    --port-name=http
  gcloud compute backend-services add-backend "$INGESTION_BACKEND" \
    --global \
    --network-endpoint-group="$INGESTION_NEG" \
    --network-endpoint-group-region="$REGION"
fi

# URL map + path matcher
if ! gcloud compute url-maps describe "$URL_MAP" >/dev/null 2>&1; then
  gcloud compute url-maps create "$URL_MAP" \
    --default-service="$FRONTEND_BACKEND"
  gcloud compute url-maps add-path-matcher "$URL_MAP" \
    --path-matcher-name=ingestion-paths \
    --default-service="$FRONTEND_BACKEND" \
    --path-rules="/ingestion/*=$INGESTION_BACKEND"
fi

# Managed cert
if ! gcloud compute ssl-certificates describe "$SSL_CERT" --global >/dev/null 2>&1; then
  gcloud compute ssl-certificates create "$SSL_CERT" \
    --domains="$DOMAIN,$WWW_DOMAIN"
fi

# Static IP
if ! gcloud compute addresses describe "$IP_NAME" --global >/dev/null 2>&1; then
  gcloud compute addresses create "$IP_NAME" --global
fi

# HTTPS proxy + forwarding rule
if ! gcloud compute target-https-proxies describe "$HTTPS_PROXY" >/dev/null 2>&1; then
  gcloud compute target-https-proxies create "$HTTPS_PROXY" \
    --ssl-certificates="$SSL_CERT" \
    --url-map="$URL_MAP"
fi

if ! gcloud compute forwarding-rules describe "$HTTPS_FR" --global >/dev/null 2>&1; then
  gcloud compute forwarding-rules create "$HTTPS_FR" \
    --global \
    --address="$IP_NAME" \
    --target-https-proxy="$HTTPS_PROXY" \
    --ports=443
fi

IP_ADDR=$(gcloud compute addresses describe "$IP_NAME" --global --format="value(address)")

echo ""
echo "Load balancer IP: ${IP_ADDR}"
echo "If this differs from your current DNS A record, update Porkbun."
echo "Managed cert can take time to become ACTIVE."
