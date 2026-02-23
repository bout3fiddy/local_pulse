#!/bin/bash
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
echo "mcp service is consolidated into frontend runtime; delegating to frontend deploy."
exec "${SCRIPT_DIR}/frontend.sh"
