#!/usr/bin/env python3
"""
Refactored E2E API Pipeline Test - Uses FastAPI app endpoints (TestClient)
"""

import json
import time
from typing import Optional

from dotenv import load_dotenv
from fastapi.testclient import TestClient

from de_onderbuik_v4.api.main_app import create_app


def wait_for_job(client: TestClient, job_id: str, timeout_s: int = 40) -> Optional[str]:
    start = time.time()
    while time.time() - start < timeout_s:
        r = client.get(f"/organizer/ingest/{job_id}/status")
        if r.status_code >= 500:
            time.sleep(1)
            continue
        if r.status_code == 404:
            # Brief backoff; job not yet visible
            time.sleep(1)
            continue
        r.raise_for_status()
        data = r.json()
        if data.get("event_id"):
            return data["event_id"]
        time.sleep(1)
    return None


def main():
    load_dotenv()
    app = create_app()
    with TestClient(app) as client:
        print("\n🚀 E2E API Pipeline - start")

        poster_text = (
            "ELEKTRON LONGING RESILIENCE at VOGELFREI Utrecht on 2024-10-31 20:00.\n"
            "Live music & performances. Early bird €18, advance €22, door €27. "
            "Student €15. Wheelchair accessible. Smart casual vibe."
        )

        form = {
            "text": poster_text,
            "extraction_mode": "auto",
            "priority": "normal",
            "session_id": "session_test",
            "organizer_id": "org_test"
        }
        resp = client.post("/organizer/ingest", data=form)
        resp.raise_for_status()
        payload = resp.json()
        job_id = payload["job_id"]
        print(f"Queued ingestion job: {job_id}")

        event_id = wait_for_job(client, job_id, timeout_s=20)
        if not event_id:
            raise RuntimeError("Timed out waiting for event_id from ingestion job")
        print(f"Extraction complete. Event ID: {event_id}")

        enr = client.post(f"/enrichment/enrich/{event_id}", params={"force_refresh": True})
        enr.raise_for_status()
        print(f"Triggered enrichment: {enr.json().get('status')}")

        time.sleep(3)

        q = client.post("/query", json={"query": "romantic dinner show amsterdam"})
        q.raise_for_status()
        qd = q.json()
        print(f"/query results: {qd.get('total_results')} (top included)")

        chat = client.post("/api/v1/chat", json={"message": "I'm looking for dinner and show tonight"})
        chat.raise_for_status()
        chd = chat.json()
        print(f"/api/v1/chat response_len={len(chd.get('response',''))} results_count={chd.get('results_count')}")

        results = qd.get("results", [])
        assert isinstance(results, list)
        assert len(results) >= 1
        first = results[0]
        meta = first.get("metadata", {})
        print("Top result metadata keys:", list(meta.keys())[:12])
        maybe_curated = {k: meta.get(k) for k in ["enriched", "enrichment_sources", "venue_rating", "venue_reviews_count"]}
        print("Curated fields (if present):", json.dumps(maybe_curated, default=str))
        print("✅ E2E API Pipeline completed")


if __name__ == "__main__":
    main()


