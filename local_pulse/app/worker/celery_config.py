"""
Celery worker configuration for Local Pulse enrichment pipeline.

This module configures the Celery application for asynchronous task processing,
including Redis broker setup and task module inclusion.
"""

import os
from celery import Celery

# Initialize Celery app with Redis broker
celery_app = Celery(
    "tasks",
    broker=os.getenv("REDIS_URL", "redis://localhost:6379"),
    backend=os.getenv("REDIS_URL", "redis://localhost:6379"),
    include=["local_pulse.app.worker.tasks"]
)

# Celery configuration
celery_app.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='UTC',
    enable_utc=True,
    # Task routing and execution settings
    task_routes={
        'enrich_event_task': {'queue': 'enrichment'},
    },
    # Worker settings
    worker_prefetch_multiplier=1,
    task_acks_late=True,
    worker_disable_rate_limits=False,
    # Result settings
    result_expires=3600,  # 1 hour
    # Retry settings
    task_default_retry_delay=60,  # 1 minute
    task_max_retries=3,
)
