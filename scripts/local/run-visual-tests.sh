#!/bin/bash
set -e

if curl -s http://localhost:8000/health > /dev/null 2>&1; then
    bunx playwright test tests/visual/ --project=desktop-1920
else
    echo "Server not running. Start with ./scripts/local/start.sh"
    echo "Then run: bunx playwright test tests/visual/"
    exit 1
fi
