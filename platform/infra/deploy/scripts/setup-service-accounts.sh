#!/usr/bin/env bash
set -euo pipefail

echo "❌ Deprecated: imperative service-account provisioning was removed."
echo "Use OpenTofu apply instead:"
echo "  ./platform/infra/scripts/tf.sh <prod|staging> apply"
exit 1
