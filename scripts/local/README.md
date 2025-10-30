# Local Development Scripts

Purpose:
    Scripts for running the complete enrichment pipeline locally from end to end.
    Useful for debugging, testing enrichment fixes, and iterating on pipeline improvements.

Workflow:
    1. Clear local database for a specific poster (or all data)
    2. Download poster image from GCS
    3. Run Stage 1: Detection + Vision Analysis
    4. Run Stage 2: Entity Enrichment
    5. View results in local frontend

Usage:
    # Full pipeline for a specific poster from GCS
    poetry run python scripts/local/run_full_pipeline.py f2e9441d-eb1a-4c3b-9c96-05bf78bb640f

    # Or step by step:
    poetry run python scripts/local/clear_poster.py f2e9441d-eb1a-4c3b-9c96-05bf78bb640f
    poetry run python scripts/local/download_poster.py f2e9441d-eb1a-4c3b-9c96-05bf78bb640f
    poetry run python scripts/local/run_stage1.py storage/posters/local/<downloaded_file>
    poetry run python scripts/local/run_stage2.py <poster_id>

Scripts:
    - clear_poster.py: Clear specific poster data from local database
    - download_poster.py: Download poster image from GCS by poster_id
    - run_stage1.py: Run Stage 1 pipeline (detection + vision analysis)
    - run_stage2.py: Run Stage 2 pipeline (entity enrichment)
    - run_full_pipeline.py: Orchestrate complete pipeline for a poster_id
    - start_frontend.sh: Start local frontend server (requires DATABASE_URL_LOCAL)

Requirements:
    - DATABASE_URL_LOCAL set in .env (postgresql://user@localhost:5432/db_name)
    - GCS credentials configured (for downloading posters)
    - Local PostgreSQL database running
