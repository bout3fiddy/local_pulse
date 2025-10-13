"""
Cloud Tasks Integration

Purpose:
    Triggers enrichment worker via Cloud Tasks when new posters are accepted.
    Provides instant processing without polling delay.
"""

import logging
import json
import os
from typing import Optional

logger = logging.getLogger(__name__)


class EnrichmentTrigger:
    """Triggers enrichment worker via Cloud Tasks."""
    
    def __init__(self):
        """Initialize Cloud Tasks client."""
        self.enabled = bool(os.getenv('GCP_PROJECT_ID'))
        self.project_id = os.getenv('GCP_PROJECT_ID')
        self.location = os.getenv('GCP_REGION', 'europe-west1')
        self.queue_name = os.getenv('CLOUD_TASKS_QUEUE', 'enrichment-queue')
        self.worker_url = os.getenv('ENRICHMENT_WORKER_URL')
        
        if self.enabled and self.worker_url:
            try:
                from google.cloud import tasks_v2
                self.client = tasks_v2.CloudTasksClient()
                self.queue_path = self.client.queue_path(
                    self.project_id,
                    self.location,
                    self.queue_name
                )
                logger.info(f"✅ Cloud Tasks enabled: {self.queue_name}")
            except Exception as e:
                logger.warning(f"⚠️  Cloud Tasks initialization failed: {e}")
                self.enabled = False
        else:
            self.enabled = False
            logger.info("📋 Cloud Tasks disabled (no GCP_PROJECT_ID or ENRICHMENT_WORKER_URL)")
    
    async def trigger_enrichment(self, poster_id: str) -> bool:
        """
        Create Cloud Task to trigger enrichment for a poster.
        
        @param poster_id: Poster UUID to enrich
        @return: Success status
        """
        if not self.enabled:
            logger.debug(f"Cloud Tasks disabled, skipping trigger for {poster_id}")
            return False
        
        try:
            from google.cloud import tasks_v2
            
            # Create task
            task = tasks_v2.Task(
                http_request=tasks_v2.HttpRequest(
                    http_method=tasks_v2.HttpMethod.POST,
                    url=f"{self.worker_url}/process",
                    headers={"Content-Type": "application/json"},
                    body=json.dumps({"poster_id": poster_id}).encode()
                )
            )
            
            # Submit task
            response = self.client.create_task(
                request={"parent": self.queue_path, "task": task}
            )
            
            logger.info(f"✅ Triggered enrichment task: {response.name}")
            return True
            
        except Exception as e:
            logger.error(f"❌ Failed to create enrichment task: {e}")
            return False


# Global instance
_trigger: Optional[EnrichmentTrigger] = None


def get_enrichment_trigger() -> EnrichmentTrigger:
    """Get or create global enrichment trigger instance."""
    global _trigger
    if _trigger is None:
        _trigger = EnrichmentTrigger()
    return _trigger

