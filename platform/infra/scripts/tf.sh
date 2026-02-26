#!/usr/bin/env bash
set -euo pipefail

if [ $# -lt 2 ]; then
  cat <<'EOF'
Usage: ./platform/infra/scripts/tf.sh <environment> <command> [extra args...]

Examples:
  ./platform/infra/scripts/tf.sh staging init
  ./platform/infra/scripts/tf.sh staging plan
  ./platform/infra/scripts/tf.sh prod apply
  ./platform/infra/scripts/tf.sh prod output service_urls

Commands:
  init      tofu init (requires backend.hcl)
  plan      tofu plan -var-file=terraform.tfvars
  apply     tofu apply -var-file=terraform.tfvars
  destroy   tofu destroy -var-file=terraform.tfvars
  import    tofu import <resource-address> <id>
  untaint   tofu untaint <resource-address>
  state     tofu state ...
  output    tofu output ...
  validate  tofu validate
  fmt       tofu fmt -recursive
EOF
  exit 1
fi

ENVIRONMENT="$1"
COMMAND="$2"
shift 2

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(git -C "${SCRIPT_DIR}" rev-parse --show-toplevel)"
ENV_DIR="${ROOT_DIR}/platform/infra/environments/${ENVIRONMENT}"
ENV_REL="platform/infra/environments/${ENVIRONMENT}"

if [ ! -d "${ENV_DIR}" ]; then
  echo "Unknown environment directory: ${ENV_DIR}"
  exit 1
fi

run_tofu_cmd() {
  if ! command -v tofu >/dev/null 2>&1; then
    echo "OpenTofu CLI (tofu) is required but not installed."
    echo "Install tofu and rerun: ./platform/infra/scripts/tf.sh ${ENVIRONMENT} ${COMMAND}"
    exit 1
  fi
  tofu "$@"
}

case "${COMMAND}" in
  init)
    if [ -f "${ENV_DIR}/backend.hcl" ]; then
      run_tofu_cmd -chdir="${ENV_REL}" init -upgrade -backend-config=backend.hcl "$@"
    else
      echo "Missing ${ENV_DIR}/backend.hcl."
      echo "Copy ${ENV_DIR}/backend.hcl.example to backend.hcl and set the GCS state bucket/prefix, then rerun init."
      exit 1
    fi
    ;;
  plan)
    run_tofu_cmd -chdir="${ENV_REL}" plan -var-file=terraform.tfvars "$@"
    ;;
  apply)
    run_tofu_cmd -chdir="${ENV_REL}" apply -var-file=terraform.tfvars "$@"
    ;;
  destroy)
    run_tofu_cmd -chdir="${ENV_REL}" destroy -var-file=terraform.tfvars "$@"
    ;;
  import)
    run_tofu_cmd -chdir="${ENV_REL}" import "$@"
    ;;
  untaint)
    run_tofu_cmd -chdir="${ENV_REL}" untaint "$@"
    ;;
  state)
    run_tofu_cmd -chdir="${ENV_REL}" state "$@"
    ;;
  output)
    run_tofu_cmd -chdir="${ENV_REL}" output "$@"
    ;;
  validate)
    run_tofu_cmd -chdir="${ENV_REL}" validate "$@"
    ;;
  fmt)
    run_tofu_cmd -chdir=platform/infra fmt -recursive "$@"
    ;;
  *)
    echo "Unsupported command: ${COMMAND}"
    exit 1
    ;;
esac
