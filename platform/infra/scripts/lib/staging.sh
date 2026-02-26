#!/usr/bin/env bash
set -euo pipefail

run_staging_release() {
  local SCRIPT_DIR="${SCRIPT_DIR:-}"
  local ROOT_DIR="${ROOT_DIR:-}"
  if [ -z "${SCRIPT_DIR}" ]; then
    SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
  fi
  if [ -z "${ROOT_DIR}" ]; then
    ROOT_DIR="$(git -C "${SCRIPT_DIR}" rev-parse --show-toplevel)"
  fi

  local SUMMARY_DIR="${ROOT_DIR}/platform/infra/generated/staging"
  local SUMMARY_FILE="${SUMMARY_DIR}/staging-release-latest.json"
  local TFVARS_FILE="${ROOT_DIR}/platform/infra/environments/staging/terraform.tfvars"

  local IMAGE_TAG
  IMAGE_TAG="$(git -C "${ROOT_DIR}" rev-parse --short HEAD 2>/dev/null || date +%Y%m%d%H%M%S)"
  local SECRET_VERSION_DEFAULT="${SECRET_VERSION_DEFAULT:-prod}"
  local SERVICES_CSV=""
  local BASE_REF=""
  local NO_TRAFFIC=0
  local PROMOTE_LATEST=0
  local SKIP_TOFU=0
  local FORCE_TOFU=0
  local KEEP_PREVIEW_OVERRIDES=0
  local SKIP_DNS_CHECK=0
  local SKIP_ARTIFACT_PRUNE=0

  while [ $# -gt 0 ]; do
    case "$1" in
      --image-tag)
        IMAGE_TAG="$2"
        shift 2
        ;;
      --secret-version-default)
        SECRET_VERSION_DEFAULT="$2"
        shift 2
        ;;
      --services)
        SERVICES_CSV="$2"
        shift 2
        ;;
      --base-ref)
        BASE_REF="$2"
        shift 2
        ;;
      --no-traffic)
        NO_TRAFFIC=1
        shift
        ;;
      --promote-latest)
        PROMOTE_LATEST=1
        shift
        ;;
      --skip-tofu)
        SKIP_TOFU=1
        shift
        ;;
      --force-tofu)
        FORCE_TOFU=1
        shift
        ;;
      --skip-artifact-prune)
        SKIP_ARTIFACT_PRUNE=1
        shift
        ;;
      --keep-preview-overrides)
        KEEP_PREVIEW_OVERRIDES=1
        shift
        ;;
      --skip-dns-check)
        SKIP_DNS_CHECK=1
        shift
        ;;
      -h|--help)
        echo "Usage: release.sh staging [options]"
        echo "  --image-tag <tag>             Image tag for staging deploy (default: git short SHA)"
        echo "  --secret-version-default <v>  Default secret version for deploy scripts (default: prod)"
        echo "  --services <csv>              Limit deploy to these services: base,frontend,enrichment,admin"
        echo "  --base-ref <ref>              Base ref for change detection (default: previous staging image tag, then origin/main)"
        echo "  --no-traffic                  Deploy with --no-traffic"
        echo "  --promote-latest              Promote latest revision traffic after deploy"
        echo "  --skip-tofu                   Skip OpenTofu apply"
        echo "  --force-tofu                  Always run OpenTofu apply even if Terraform graph is unchanged"
        echo "  --skip-artifact-prune         Skip post-release Artifact Registry version pruning"
        echo "  --keep-preview-overrides      Keep staging secret_versions auto tfvars file"
        echo "  --skip-dns-check              Skip staging DNS/LB IP mismatch guard (break-glass)"
        return 0
        ;;
      *)
        echo "Unknown option: $1" >&2
        return 1
        ;;
    esac
  done

  require_command jq
  if [ "${SKIP_DNS_CHECK}" = "0" ]; then
    require_command dig
    require_command gcloud
  fi

  check_staging_dns_alignment() {
    local tfvars_file="$1"

    local site_url
    site_url="$(read_tfvar_string "${tfvars_file}" "site_url")"
    if [ -z "${site_url}" ]; then
      echo "Staging DNS guard: missing site_url in ${tfvars_file}; aborting release."
      return 1
    fi

    local host
    host="${site_url#https://}"
    host="${host#http://}"
    host="${host%%/*}"
    if [ -z "${host}" ]; then
      echo "Staging DNS guard: unable to parse host from site_url=${site_url}; aborting release."
      return 1
    fi

    local lb_prefix
    lb_prefix="$(read_tfvar_string "${tfvars_file}" "lb_name_prefix")"
    if [ -z "${lb_prefix}" ]; then
      lb_prefix="lp-staging"
    fi

    local forwarding_rule="${lb_prefix}-https-fr"
    local project_id
    project_id="$(read_tfvar_string "${tfvars_file}" "project_id")"
    if [ -z "${project_id}" ] || [ "${project_id}" = "(unset)" ]; then
      echo "Staging DNS guard: project_id missing in ${tfvars_file}; aborting release."
      return 1
    fi

    local expected_ip
    expected_ip="$(
      gcloud compute forwarding-rules describe "${forwarding_rule}" \
        --global \
        --project "${project_id}" \
        --format='value(IPAddress)' 2>/dev/null || true
    )"

    local expected_source
    expected_source="forwarding rule ${forwarding_rule}"
    if [ -z "${expected_ip}" ]; then
      local address_name="${lb_prefix}-lb-ip"
      expected_ip="$(
        gcloud compute addresses describe "${address_name}" \
          --global \
          --project "${project_id}" \
          --format='value(address)' 2>/dev/null || true
      )"
      expected_source="global address ${address_name}"
    fi

    if [ -z "${expected_ip}" ]; then
      echo "Staging DNS guard: neither ${forwarding_rule} nor ${lb_prefix}-lb-ip found yet; skipping mismatch check."
      return 0
    fi

    local observed_ips
    observed_ips="$(dig +short "${host}" A | tr '\n' ' ' | xargs || true)"
    if [ -z "${observed_ips}" ]; then
      echo "Staging DNS guard: no A record found for ${host}; aborting release."
      return 1
    fi

    case " ${observed_ips} " in
      *" ${expected_ip} "*) ;;
      *)
        echo "Staging DNS guard failed:"
        echo "  host: ${host}"
        echo "  dns A records: ${observed_ips}"
        echo "  expected LB IP (${expected_source}): ${expected_ip}"
        echo "Update DNS before releasing, or use --skip-dns-check for an explicit break-glass override."
        return 1
        ;;
    esac
  }

  if [ "${SKIP_DNS_CHECK}" = "0" ]; then
    check_staging_dns_alignment "${TFVARS_FILE}"
  fi

  if [ "${KEEP_PREVIEW_OVERRIDES}" = "0" ]; then
    rm -f "${ROOT_DIR}/platform/infra/environments/staging/secret_versions.auto.tfvars.json"
  fi

  resolve_detection_base_ref() {
    local ref="${BASE_REF}"
    if [ -z "${ref}" ] && [ -f "${SUMMARY_FILE}" ]; then
      local prev_tag
      prev_tag="$(jq -r '.release.image_tag // empty' "${SUMMARY_FILE}" 2>/dev/null || true)"
      if [ -n "${prev_tag}" ] && git -C "${ROOT_DIR}" rev-parse -q --verify "${prev_tag}^{commit}" >/dev/null 2>&1; then
        ref="${prev_tag}"
      fi
    fi
    if [ -z "${ref}" ] && git -C "${ROOT_DIR}" show-ref --verify --quiet refs/remotes/origin/main; then
      ref="origin/main"
    fi
    echo "${ref}"
  }

  infra_graph_changed_since_ref() {
    local ref="$1"
    local merge_base
    local changed
    merge_base="$(git -C "${ROOT_DIR}" merge-base "${ref}" HEAD 2>/dev/null || true)"
    if [ -z "${merge_base}" ]; then
      merge_base="${ref}"
    fi
    changed="$(git -C "${ROOT_DIR}" diff --name-only "${merge_base}...HEAD" -- \
      platform/infra/environments/ \
      platform/infra/modules/ \
      platform/infra/stacks/ || true)"
    if [ -n "${changed}" ]; then
      return 0
    fi
    return 1
  }

  local DETECTION_BASE_REF
  DETECTION_BASE_REF="$(resolve_detection_base_ref)"

  if [ -z "${SERVICES_CSV}" ]; then
    if [ -n "${DETECTION_BASE_REF}" ]; then
      SERVICES_CSV="$("${ROOT_DIR}/platform/infra/scripts/detect_changed_services.sh" --base-ref "${DETECTION_BASE_REF}")"
    else
      SERVICES_CSV="$("${ROOT_DIR}/platform/infra/scripts/detect_changed_services.sh")"
    fi
  fi
  if [ -z "${SERVICES_CSV}" ]; then
    local no_service_reason="no-deployable-service-changes"
    if [ "${SKIP_TOFU}" = "0" ]; then
      echo "No deployable service changes detected; applying OpenTofu only."
      "${ROOT_DIR}/platform/infra/scripts/tf.sh" staging apply -auto-approve
      no_service_reason="terraform-only-release"
    else
      echo "No deployable service changes detected; nothing to release."
    fi

    mkdir -p "${SUMMARY_DIR}"
    jq -n \
      --arg created_at "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
      --arg environment "staging" \
      --arg image_tag "${IMAGE_TAG}" \
      --arg services "" \
      --arg build_mode "none" \
      --arg base_reason "${no_service_reason}" \
      --arg base_input_hash "" \
      --argjson base_rebuilt false \
      '{created_at: $created_at, environment: $environment, release: {image_tag: $image_tag, services: $services, build: $build_mode}, base: {rebuilt: $base_rebuilt, reason: $base_reason, input_hash: $base_input_hash}}' \
      > "${SUMMARY_FILE}"

    echo "Staging release summary written: ${SUMMARY_FILE}"
    echo "  base_rebuilt: false"
    echo "  base_reason: ${no_service_reason}"
    return 0
  fi

  if [ "${SKIP_TOFU}" = "0" ] && [ "${FORCE_TOFU}" = "0" ] && [ -n "${DETECTION_BASE_REF}" ]; then
    if ! infra_graph_changed_since_ref "${DETECTION_BASE_REF}"; then
      SKIP_TOFU=1
      echo "No Terraform graph changes detected since ${DETECTION_BASE_REF}; skipping OpenTofu apply."
      echo "Use --force-tofu to override."
    fi
  fi

  local release_args=(
    --environment staging
    --image-tag "${IMAGE_TAG}"
    --secret-version-default "${SECRET_VERSION_DEFAULT}"
    --services "${SERVICES_CSV}"
    --build-cloudbuild
  )
  if [ "${NO_TRAFFIC}" = "1" ]; then
    release_args+=(--no-traffic)
  fi
  if [ "${PROMOTE_LATEST}" = "1" ]; then
    release_args+=(--promote-latest)
  fi
  if [ "${SKIP_TOFU}" = "1" ]; then
    release_args+=(--skip-tofu)
  fi
  if [ "${SKIP_ARTIFACT_PRUNE}" = "1" ]; then
    release_args+=(--skip-artifact-prune)
  fi

  run_release_core "${release_args[@]}"

  local base_rebuilt="${RELEASE_BASE_REBUILT:-0}"
  local base_reason="${RELEASE_BASE_REBUILD_REASON:-unset}"
  local base_input_hash="${RELEASE_BASE_INPUT_HASH:-}"
  local base_rebuilt_json="false"
  if [ "${base_rebuilt}" = "1" ] || [ "${base_rebuilt}" = "true" ]; then
    base_rebuilt_json="true"
  fi

  mkdir -p "${SUMMARY_DIR}"
  jq -n \
    --arg created_at "$(date -u +%Y-%m-%dT%H:%M:%SZ)" \
    --arg environment "staging" \
    --arg image_tag "${IMAGE_TAG}" \
    --arg services "${SERVICES_CSV}" \
    --arg base_reason "${base_reason}" \
    --arg base_input_hash "${base_input_hash}" \
    --argjson base_rebuilt "${base_rebuilt_json}" \
    '{created_at: $created_at, environment: $environment, release: {image_tag: $image_tag, services: $services, build: "cloudbuild"}, base: {rebuilt: $base_rebuilt, reason: $base_reason, input_hash: $base_input_hash}}' \
    > "${SUMMARY_FILE}"

  echo "Staging release summary written: ${SUMMARY_FILE}"
  echo "  base_rebuilt: ${base_rebuilt_json}"
  echo "  base_reason: ${base_reason}"
  if [ -n "${base_input_hash}" ]; then
    echo "  base_input_hash: ${base_input_hash}"
  fi
}
