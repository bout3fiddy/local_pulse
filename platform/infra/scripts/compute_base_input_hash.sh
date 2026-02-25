#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(git -C "$(dirname "${BASH_SOURCE[0]}")" rev-parse --show-toplevel)"

BASE_INPUT_FILES=(
  "platform/infra/deploy/dockerfiles/Dockerfile.base"
  "platform/infra/deploy/scripts/base.sh"
)

tmp_file="$(mktemp)"
trap 'rm -f "${tmp_file}"' EXIT

for rel_path in "${BASE_INPUT_FILES[@]}"; do
  abs_path="${ROOT_DIR}/${rel_path}"
  if [ ! -f "${abs_path}" ]; then
    echo "Missing base input file: ${rel_path}" >&2
    exit 1
  fi
  printf '%s\n' "--- ${rel_path} ---" >> "${tmp_file}"
  cat "${abs_path}" >> "${tmp_file}"
  printf '\n' >> "${tmp_file}"
done

if command -v sha256sum >/dev/null 2>&1; then
  digest="$(sha256sum "${tmp_file}" | awk '{print $1}')"
elif command -v shasum >/dev/null 2>&1; then
  digest="$(shasum -a 256 "${tmp_file}" | awk '{print $1}')"
else
  echo "Missing required hash command: sha256sum or shasum" >&2
  exit 1
fi

# Short digest keeps tags readable and within registry tag limits.
echo "${digest:0:12}"
