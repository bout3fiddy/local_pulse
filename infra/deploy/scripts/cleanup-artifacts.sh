#!/bin/bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
source "${SCRIPT_DIR}/config.sh"

REPO_NAME="${AR_REPO:-localpulse}"
LOCATION="${LOCATION:-${REGION}}"
DRY_RUN="${DRY_RUN:-0}"
KEEP_RELEASE_TAGS="${KEEP_RELEASE_TAGS:-1}"
KEEP_MOST_RECENT_COUNT="${KEEP_MOST_RECENT_COUNT:-10}"
OLDER_THAN="${OLDER_THAN:-3600s}"
TAG_PREFIXES_JSON=${TAG_PREFIXES_JSON:-"\"buildcache\", \"python-\""}

usage() {
  cat <<EOM
Usage: AR_REPO=<repo> LOCATION=<location> DRY_RUN=0/1 KEEP_RELEASE_TAGS=1/0 KEEP_MOST_RECENT_COUNT=10 OLDER_THAN=3600s TAG_PREFIXES_JSON='\"buildcache\", \"python-\"' ./cleanup-artifacts.sh
Defaults: AR_REPO=localpulse, LOCATION=${REGION}, KEEP_RELEASE_TAGS=1, KEEP_MOST_RECENT_COUNT=10, OLDER_THAN=3600s
EOM
}

mktemp_policy() {
  local policy_file
  policy_file=$(mktemp)
  if [[ "$KEEP_RELEASE_TAGS" == "1" ]]; then
    cat >"$policy_file" <<POLICY
[
  {
    "name": "keep-release-tags",
    "action": { "type": "Keep" },
    "condition": {
      "tagState": "tagged",
      "tagPrefixes": [${TAG_PREFIXES_JSON}]
    }
  },
  {
    "name": "keep-most-recent-${KEEP_MOST_RECENT_COUNT}",
    "action": { "type": "Keep" },
    "mostRecentVersions": {
      "keepCount": ${KEEP_MOST_RECENT_COUNT}
    }
  },
  {
    "name": "delete-untagged-older-than-${OLDER_THAN}",
    "action": { "type": "Delete" },
    "condition": {
      "tagState": "untagged",
      "olderThan": "${OLDER_THAN}"
    }
  }
]
POLICY
  else
    cat >"$policy_file" <<POLICY
[
  {
    "name": "keep-most-recent-${KEEP_MOST_RECENT_COUNT}",
    "action": { "type": "Keep" },
    "mostRecentVersions": {
      "keepCount": ${KEEP_MOST_RECENT_COUNT}
    }
  },
  {
    "name": "delete-untagged-older-than-${OLDER_THAN}",
    "action": { "type": "Delete" },
    "condition": {
      "tagState": "untagged",
      "olderThan": "${OLDER_THAN}"
    }
  }
]
POLICY
  fi
  echo "$policy_file"
}

main() {
  local policy_file
  policy_file=$(mktemp_policy)
  trap 'rm -f "${policy_file:-}"' EXIT

  local dry_flag="--no-dry-run"
  if [[ "$DRY_RUN" == "1" ]]; then
    dry_flag="--dry-run"
  fi

  gcloud artifacts repositories set-cleanup-policies "$REPO_NAME" \
    --project="$PROJECT_ID" \
    --location="$LOCATION" \
    --policy="$policy_file" \
    $dry_flag

  gcloud artifacts repositories list-cleanup-policies "$REPO_NAME" \
    --project="$PROJECT_ID" \
    --location="$LOCATION"
}

main "$@"
