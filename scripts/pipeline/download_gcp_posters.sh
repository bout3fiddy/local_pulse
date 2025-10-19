#!/bin/bash
#
# Download posters from GCP Cloud Storage bucket for local testing
#
# Usage:
#   ./scripts/pipeline/download_gcp_posters.sh [num_posters]
#
# Examples:
#   ./scripts/pipeline/download_gcp_posters.sh 5    # Download 5 posters
#   ./scripts/pipeline/download_gcp_posters.sh      # Download all posters
#

set -e

NUM_POSTERS=${1:-10}  # Default to 10 posters

echo "📦 Downloading posters from GCP Cloud Storage..."
echo "   Bucket: gs://localpulse-posters/posters/accepted/"
echo "   Count: ${NUM_POSTERS}"
echo ""

# Create local storage directory
mkdir -p storage/posters/test

# Download posters
if [ "$NUM_POSTERS" = "all" ]; then
    echo "📥 Downloading ALL posters..."
    gsutil -m cp "gs://localpulse-posters/posters/accepted/*" storage/posters/test/
else
    echo "📥 Downloading ${NUM_POSTERS} posters..."
    gsutil ls "gs://localpulse-posters/posters/accepted/" | head -n ${NUM_POSTERS} | while read file; do
        gsutil cp "$file" storage/posters/test/
    done
fi

DOWNLOADED=$(ls -1 storage/posters/test/ | wc -l | xargs)
echo ""
echo "✅ Downloaded ${DOWNLOADED} poster(s) to storage/posters/test/"
echo ""
echo "Next steps:"
echo "  1. Set up local database:"
echo "     export DATABASE_URL=\"postgresql://localhost:5432/local_pulse_dev\""
echo "     python scripts/db/run_local_migrations.py"
echo ""
echo "  2. Process posters locally:"
echo "     python -m apps.de_onderbuik.scrapers.extract storage/posters/test/POSTER_FILE.jpg --force"
echo ""
echo "  3. Start local frontend:"
echo "     cd apps/frontend && ./start.sh"

