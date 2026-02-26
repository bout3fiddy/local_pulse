#!/usr/bin/env bash
set -euo pipefail

echo "❌ Deprecated: imperative domain mapping was removed."
echo "Use OpenTofu apply instead:"
echo "  ./platform/infra/scripts/tf.sh <prod|staging> apply"
exit 1
