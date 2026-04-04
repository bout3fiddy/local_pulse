#!/usr/bin/env bash
# Deploy Local Pulse to Railway (production).
#
# Usage:
#   ./platform/infra/scripts/deploy.sh "my release summary"
set -euo pipefail

MSG="${1:-deploy $(git rev-parse --short HEAD)}"

echo "==> Deploying to production..."
railway up --service queue-worker --detach -m "$MSG"
railway up --service frontend --detach -m "$MSG"
echo "==> Deployed. Verify with: railway service status --all"
