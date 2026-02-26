#!/usr/bin/env bash
set -euo pipefail

usage() {
  cat <<'EOF'
Usage: ./platform/infra/scripts/release.sh <command> [options]

Commands:
  staging
  promote
  suspend-staging

Use each command for workflow-specific flags.
EOF
}

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(git -C "${SCRIPT_DIR}" rev-parse --show-toplevel)"

source "${SCRIPT_DIR}/lib/common.sh"
source "${SCRIPT_DIR}/lib/release-core.sh"
source "${SCRIPT_DIR}/lib/staging-lifecycle.sh"
source "${SCRIPT_DIR}/lib/staging.sh"
source "${SCRIPT_DIR}/lib/promote.sh"

if [ $# -lt 1 ]; then
  usage
  exit 1
fi

COMMAND="$1"
shift

case "${COMMAND}" in
  staging)
    run_staging_release "$@"
    ;;
  promote)
    run_promote "$@"
    ;;
  suspend-staging)
    suspend_staging_services "$@"
    ;;
  -h|--help)
    usage
    ;;
  *)
    echo "Unknown command: ${COMMAND}" >&2
    usage
    exit 1
    ;;
esac
