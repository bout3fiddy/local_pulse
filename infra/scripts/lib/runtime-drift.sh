#!/usr/bin/env bash
set -euo pipefail

normalize_bool() {
  local value
  value="$(echo "${1:-}" | tr '[:upper:]' '[:lower:]')"
  case "${value}" in
    1|true|yes|on) echo "true" ;;
    0|false|no|off) echo "false" ;;
    *) echo "${value}" ;;
  esac
}

normalize_timeout() {
  local value="${1:-}"
  value="${value%s}"
  echo "${value}"
}

run_runtime_drift_check() {
  local project_id=""
  local region=""
  local checks=()

  while [ $# -gt 0 ]; do
    case "$1" in
      --project)
        project_id="$2"
        shift 2
        ;;
      --region)
        region="$2"
        shift 2
        ;;
      --check)
        checks+=("$2")
        shift 2
        ;;
      *)
        echo "Unknown runtime drift option: $1" >&2
        return 1
        ;;
    esac
  done

  if [ -z "${project_id}" ] || [ -z "${region}" ]; then
    echo "Runtime drift check missing --project or --region." >&2
    return 1
  fi

  if [ ${#checks[@]} -eq 0 ]; then
    echo "Runtime drift check: no selected services."
    return 0
  fi

  require_command gcloud
  require_command jq

  local failures=0
  local spec=""
  for spec in "${checks[@]}"; do
    IFS=':' read -r enabled service_name expected_cpu expected_memory expected_concurrency expected_min expected_max expected_cpu_throttling expected_cpu_boost expected_timeout <<< "${spec}"
    if [ "${enabled}" != "1" ]; then
      continue
    fi

    local json
    json="$(gcloud run services describe "${service_name}" --project "${project_id}" --region "${region}" --format json 2>/dev/null || true)"
    if [ -z "${json}" ]; then
      echo "Runtime drift check failed: unable to describe service ${service_name}."
      failures=1
      continue
    fi

    local actual_cpu
    local actual_memory
    local actual_concurrency
    local actual_min
    local actual_max
    local actual_cpu_throttling
    local actual_cpu_boost
    local actual_timeout

    actual_cpu="$(jq -r '(.spec.template.spec.containers[0].resources.limits.cpu // .template.containers[0].resources.limits.cpu // "") | tostring' <<< "${json}")"
    actual_memory="$(jq -r '(.spec.template.spec.containers[0].resources.limits.memory // .template.containers[0].resources.limits.memory // "") | tostring' <<< "${json}")"
    actual_concurrency="$(jq -r '(.spec.template.spec.containerConcurrency // .template.maxInstanceRequestConcurrency // 80) | tostring' <<< "${json}")"
    actual_min="$(jq -r '(.spec.template.metadata.annotations["autoscaling.knative.dev/minScale"] // .template.annotations["autoscaling.knative.dev/minScale"] // .template.scaling.minInstanceCount // 0) | tostring' <<< "${json}")"
    actual_max="$(jq -r '(.spec.template.metadata.annotations["autoscaling.knative.dev/maxScale"] // .template.annotations["autoscaling.knative.dev/maxScale"] // .template.scaling.maxInstanceCount // "") | tostring' <<< "${json}")"
    actual_cpu_throttling="$(jq -r '(
      .spec.template.metadata.annotations["run.googleapis.com/cpu-throttling"]
      // .template.annotations["run.googleapis.com/cpu-throttling"]
      // (if .template.containers[0].resources.cpuIdle? == true then "true" elif .template.containers[0].resources.cpuIdle? == false then "false" else "" end)
      // ""
    ) | tostring' <<< "${json}")"
    actual_cpu_boost="$(jq -r '(
      .spec.template.metadata.annotations["run.googleapis.com/startup-cpu-boost"]
      // .template.annotations["run.googleapis.com/startup-cpu-boost"]
      // (if .template.containers[0].resources.startupCpuBoost? == true then "true" elif .template.containers[0].resources.startupCpuBoost? == false then "false" else "" end)
      // ""
    ) | tostring' <<< "${json}")"
    actual_timeout="$(jq -r '(.spec.template.spec.timeoutSeconds // .template.timeout // "") | tostring' <<< "${json}")"

    if [ -z "${actual_cpu_throttling}" ]; then
      actual_cpu_throttling="true"
    fi
    if [ -z "${actual_cpu_boost}" ]; then
      actual_cpu_boost="false"
    fi

    actual_cpu_throttling="$(normalize_bool "${actual_cpu_throttling}")"
    actual_cpu_boost="$(normalize_bool "${actual_cpu_boost}")"
    expected_cpu_throttling="$(normalize_bool "${expected_cpu_throttling}")"
    expected_cpu_boost="$(normalize_bool "${expected_cpu_boost}")"
    actual_timeout="$(normalize_timeout "${actual_timeout}")"
    expected_timeout="$(normalize_timeout "${expected_timeout}")"

    local service_failures=0

    if [ "${actual_cpu}" != "${expected_cpu}" ]; then
      echo "Runtime drift [${service_name}] cpu expected=${expected_cpu} actual=${actual_cpu}"
      service_failures=1
    fi
    if [ "${actual_memory}" != "${expected_memory}" ]; then
      echo "Runtime drift [${service_name}] memory expected=${expected_memory} actual=${actual_memory}"
      service_failures=1
    fi
    if [ "${actual_concurrency}" != "${expected_concurrency}" ]; then
      echo "Runtime drift [${service_name}] concurrency expected=${expected_concurrency} actual=${actual_concurrency}"
      service_failures=1
    fi
    if [ "${actual_min}" != "${expected_min}" ]; then
      echo "Runtime drift [${service_name}] min_instances expected=${expected_min} actual=${actual_min}"
      service_failures=1
    fi
    if [ -n "${expected_max}" ] && [ "${actual_max}" != "${expected_max}" ]; then
      echo "Runtime drift [${service_name}] max_instances expected=${expected_max} actual=${actual_max}"
      service_failures=1
    fi
    if [ "${actual_cpu_throttling}" != "${expected_cpu_throttling}" ]; then
      echo "Runtime drift [${service_name}] cpu_throttling expected=${expected_cpu_throttling} actual=${actual_cpu_throttling}"
      service_failures=1
    fi
    if [ "${actual_cpu_boost}" != "${expected_cpu_boost}" ]; then
      echo "Runtime drift [${service_name}] cpu_boost expected=${expected_cpu_boost} actual=${actual_cpu_boost}"
      service_failures=1
    fi
    if [ -n "${expected_timeout}" ] && [ "${actual_timeout}" != "${expected_timeout}" ]; then
      echo "Runtime drift [${service_name}] timeout expected=${expected_timeout} actual=${actual_timeout}"
      service_failures=1
    fi

    if [ "${service_failures}" = "1" ]; then
      failures=1
    else
      echo "Runtime drift check ok: ${service_name}"
    fi
  done

  if [ "${failures}" = "1" ]; then
    echo "Runtime drift check failed."
    return 1
  fi

  echo "Runtime drift check passed."
}
