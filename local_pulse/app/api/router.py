"""
FastAPI router configuration for Local Pulse API endpoints.

This module sets up the API routes and connects them to endpoint handlers.
"""

from fastapi import APIRouter, BackgroundTasks, Form, Response
from .endpoints import health_check, whatsapp_webhook

# Create API router
router = APIRouter()

# Health check endpoint
router.add_api_route(
    "/health",
    health_check,
    methods=["GET"],
    status_code=200,
    summary="Health Check",
    description="Check if the service is running and healthy"
)

# WhatsApp webhook endpoint
router.add_api_route(
    "/webhook/whatsapp",
    whatsapp_webhook,
    methods=["POST"],
    summary="WhatsApp Webhook",
    description="Handle incoming WhatsApp messages from Twilio"
)
