#!/usr/bin/env bash
# Deploy the working tree to production without merging to `main`.
# A merge to `main` deploys by itself and replaces whatever this shipped.
#
# Usage:
#   ./platform/infra/scripts/deploy.sh "my release summary"
set -euo pipefail

cd "$(dirname "$0")/../../.."
MSG="${1:-deploy $(git rev-parse --short HEAD)}"

echo "==> Deploying frontend to production..."
# `railway.toml` selects the Dockerfile. Closed stdin: the CLI can wait on it.
railway up --service frontend --detach -m "$MSG" </dev/null
echo "==> Uploaded. Follow it with: railway deployment list --service frontend"
