"""
Pub/Sub Bridge Service for Static Site Generator.

Purpose:
    Cloud Run Service that listens to Pub/Sub push subscriptions and triggers
    the static site generator Cloud Run Job.

Workflow:
    1. Receives Pub/Sub push message from "site-rebuild" topic
    2. Triggers static-site-generator Cloud Run Job
    3. Returns success/failure response

Design Decisions:
    - Minimal FastAPI service for Pub/Sub push endpoint
    - Uses Cloud Run Jobs API to trigger job execution
    - Handles Pub/Sub message format correctly
"""

import logging
import os
from fastapi import FastAPI, Request, HTTPException
try:
    from google.cloud import run_v2
    from google.api_core import exceptions
except ImportError:
    # Fallback: use gcloud CLI if library not available
    import subprocess
    run_v2 = None

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = FastAPI()

PROJECT_ID = os.getenv("PROJECT_ID", "localpulse-469114")
REGION = os.getenv("REGION", "europe-west1")
JOB_NAME = os.getenv("JOB_NAME", "static-site-generator")


@app.post("/pubsub-push")
async def pubsub_push_handler(request: Request):
    """
    Handle Pub/Sub push subscription messages.
    
    Message format: {'message': {'attributes': {'poster_id': '<uuid>'}}}
    
    @type request: Request
    @param request: FastAPI request object
    
    @rtype: dict
    @return: Status response
    """
    try:
        body = await request.json()
        logger.info(f"📨 Received Pub/Sub push: {body}")  # Log full message for debugging
        
        # Extract poster_id from Pub/Sub message attributes (optional)
        poster_id = body.get('message', {}).get('attributes', {}).get('poster_id')
        
        if poster_id:
            logger.info(f"📨 Received Pub/Sub message for poster_id={poster_id}")
        else:
            logger.info("📨 Received Pub/Sub message (no poster_id)")
        
        # Trigger Cloud Run Job
        logger.info(f"🚀 Triggering Cloud Run Job: {JOB_NAME}")
        
        if run_v2:
            # Use Cloud Run API client
            client = run_v2.JobsClient()
            job_path = f"projects/{PROJECT_ID}/locations/{REGION}/jobs/{JOB_NAME}"
            
            request_obj = run_v2.RunJobRequest(
                name=job_path
            )
            
            operation = client.run_job(request=request_obj)
            logger.info(f"✅ Job execution started: {operation}")
        else:
            # Fallback: use gcloud CLI
            import subprocess
            result = subprocess.run(
                [
                    "gcloud", "run", "jobs", "execute", JOB_NAME,
                    "--region", REGION,
                    "--project", PROJECT_ID,
                    "--quiet"
                ],
                capture_output=True,
                text=True
            )
            if result.returncode == 0:
                logger.info(f"✅ Job execution started via gcloud CLI")
            else:
                raise Exception(f"Failed to trigger job: {result.stderr}")
        
        return {
            "status": "success",
            "message": f"Triggered job {JOB_NAME}",
            "poster_id": poster_id
        }
        
    except Exception as e:
        error_details = {
            "error": str(e),
            "error_type": type(e).__name__,
            "job_name": JOB_NAME,
            "project": PROJECT_ID,
            "region": REGION
        }
        if "NotFound" in str(type(e)) or "not found" in str(e).lower():
            logger.error(f"❌ Job not found: {JOB_NAME}")
            raise HTTPException(status_code=404, detail=f"Job {JOB_NAME} not found")
        logger.error(f"❌ Failed to trigger job: {error_details}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@app.get("/health")
async def health_check():
    """
    Health check endpoint.
    
    @rtype: dict
    @return: Health status
    """
    return {
        "status": "healthy",
        "service": "pubsub-bridge",
        "job_name": JOB_NAME
    }


if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8080))
    uvicorn.run(app, host="0.0.0.0", port=port)

