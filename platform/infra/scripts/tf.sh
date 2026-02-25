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
  init      terraform init (requires backend.hcl)
  plan      terraform plan -var-file=terraform.tfvars
  apply     terraform apply -var-file=terraform.tfvars
  destroy   terraform destroy -var-file=terraform.tfvars
  import    terraform import <resource-address> <id>
  untaint   terraform untaint <resource-address>
  state     terraform state ...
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
ROOT_DIR="$(git -C "${SCRIPT_DIR}" rev-parse --show-toplevel)"
ENV_DIR="${ROOT_DIR}/platform/infra/environments/${ENVIRONMENT}"
ENV_REL="platform/infra/environments/${ENVIRONMENT}"
TERRAFORM_IMAGE="${TERRAFORM_IMAGE:-hashicorp/terraform:1.7.5}"

if [ ! -d "${ENV_DIR}" ]; then
  echo "Unknown environment directory: ${ENV_DIR}"
  exit 1
fi

run_terraform_cmd() {
  # Prefer OpenTofu when available (Terraform >=1.7 is BUSL and may not be
  # installed on all dev machines).
  if command -v tofu >/dev/null 2>&1; then
    tofu "$@"
    return
  fi

  if command -v terraform >/dev/null 2>&1; then
    terraform "$@"
    return
  fi

  local docker_args=(
    --rm
    -v "${ROOT_DIR}:/workspace"
    -w /workspace
  )

  # Allow Dockerized Terraform to reuse gcloud ADC credentials for GCS backend/provider auth.
  if [ -d "${HOME}/.config/gcloud" ]; then
    docker_args+=(-v "${HOME}/.config/gcloud:/root/.config/gcloud:ro")
    docker_args+=(-e CLOUDSDK_CONFIG=/root/.config/gcloud)
    if [ -f "${HOME}/.config/gcloud/application_default_credentials.json" ]; then
      docker_args+=(-e GOOGLE_APPLICATION_CREDENTIALS=/root/.config/gcloud/application_default_credentials.json)
    fi
  fi

  docker run "${docker_args[@]}" "${TERRAFORM_IMAGE}" "$@"
}

case "${COMMAND}" in
  init)
    if [ -f "${ENV_DIR}/backend.hcl" ]; then
      run_terraform_cmd -chdir="${ENV_REL}" init -upgrade -backend-config=backend.hcl "$@"
    else
      echo "Missing ${ENV_DIR}/backend.hcl."
      echo "Copy ${ENV_DIR}/backend.hcl.example to backend.hcl and set the GCS state bucket/prefix, then rerun init."
      exit 1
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
  import)
    run_terraform_cmd -chdir="${ENV_REL}" import "$@"
    ;;
  untaint)
    run_terraform_cmd -chdir="${ENV_REL}" untaint "$@"
    ;;
  state)
    run_terraform_cmd -chdir="${ENV_REL}" state "$@"
    ;;
  output)
    run_terraform_cmd -chdir="${ENV_REL}" output "$@"
    ;;
  validate)
    run_terraform_cmd -chdir="${ENV_REL}" validate "$@"
    ;;
  fmt)
    run_terraform_cmd -chdir=platform/infra fmt -recursive "$@"
    ;;
  *)
    echo "Unsupported command: ${COMMAND}"
    exit 1
    ;;
esac
