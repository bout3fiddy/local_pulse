#!/usr/bin/env bash
set -euo pipefail

if [ $# -lt 2 ]; then
  cat <<'EOF'
Usage: ./infra/scripts/tf.sh <environment> <command> [extra args...]

Examples:
  ./infra/scripts/tf.sh staging init
  ./infra/scripts/tf.sh staging plan
  ./infra/scripts/tf.sh prod apply
  ./infra/scripts/tf.sh prod output service_urls

Commands:
  init      terraform init (uses backend.hcl when present)
  plan      terraform plan -var-file=terraform.tfvars
  apply     terraform apply -var-file=terraform.tfvars
  destroy   terraform destroy -var-file=terraform.tfvars
  output    terraform output ...
  validate  terraform validate
  fmt       terraform fmt -recursive
EOF
  exit 1
fi

ENVIRONMENT="$1"
COMMAND="$2"
shift 2

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(cd "${SCRIPT_DIR}/../.." && pwd)"
ENV_DIR="${ROOT_DIR}/infra/environments/${ENVIRONMENT}"
ENV_REL="infra/environments/${ENVIRONMENT}"
TERRAFORM_IMAGE="${TERRAFORM_IMAGE:-hashicorp/terraform:1.7.5}"

if [ ! -d "${ENV_DIR}" ]; then
  echo "Unknown environment directory: ${ENV_DIR}"
  exit 1
fi

run_terraform_cmd() {
  if command -v terraform >/dev/null 2>&1; then
    terraform "$@"
    return
  fi

  docker run --rm \
    -v "${ROOT_DIR}:/workspace" \
    -w /workspace \
    "${TERRAFORM_IMAGE}" \
    "$@"
}

case "${COMMAND}" in
  init)
    if [ -f "${ENV_DIR}/backend.hcl" ]; then
      run_terraform_cmd -chdir="${ENV_REL}" init -upgrade -backend-config=backend.hcl "$@"
    else
      echo "No backend.hcl found in ${ENV_DIR}; running local init with backend disabled."
      run_terraform_cmd -chdir="${ENV_REL}" init -upgrade -backend=false "$@"
    fi
    ;;
  plan)
    run_terraform_cmd -chdir="${ENV_REL}" plan -var-file=terraform.tfvars "$@"
    ;;
  apply)
    run_terraform_cmd -chdir="${ENV_REL}" apply -var-file=terraform.tfvars "$@"
    ;;
  destroy)
    run_terraform_cmd -chdir="${ENV_REL}" destroy -var-file=terraform.tfvars "$@"
    ;;
  output)
    run_terraform_cmd -chdir="${ENV_REL}" output "$@"
    ;;
  validate)
    run_terraform_cmd -chdir="${ENV_REL}" validate "$@"
    ;;
  fmt)
    run_terraform_cmd -chdir=infra fmt -recursive "$@"
    ;;
  *)
    echo "Unsupported command: ${COMMAND}"
    exit 1
    ;;
esac
