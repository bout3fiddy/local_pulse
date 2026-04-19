#!/usr/bin/env bash
# Deploy Local Pulse to Railway (production).
#
# The `frontend` service now runs the TS backend (Dockerfile.backend).
# This script pins the service's `build.dockerfilePath` so an unstage
# Railway config can't silently fall back to the retired
# `Dockerfile.frontend`. `railway up` then builds + rolls out the image.
#
# Usage:
#   ./platform/infra/scripts/deploy.sh "my release summary"
set -euo pipefail

DOCKERFILE_PATH="platform/infra/deploy/dockerfiles/Dockerfile.backend"
MSG="${1:-deploy $(git rev-parse --short HEAD)}"

echo "==> Ensuring frontend builds ${DOCKERFILE_PATH}..."
railway environment edit \
  --service-config frontend build.dockerfilePath "${DOCKERFILE_PATH}" >/dev/null

echo "==> Deploying frontend to production..."
railway up --service frontend --detach -m "$MSG"
echo "==> Deployed. Verify with: railway service status --all"
