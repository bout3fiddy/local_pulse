#!/bin/bash

# Local Pulse WhatsApp Bot - Quick Production Deployment
# Ultra-fast deployment script for development iterations
# Usage: ./quick_deploy.sh

set -e

# Colors for output
GREEN='\033[0;32m'
BLUE='\033[0;34m'
PURPLE='\033[0;35m'
NC='\033[0m'

log_info() { echo -e "${BLUE}ℹ️  $1${NC}"; }
log_success() { echo -e "${GREEN}✅ $1${NC}"; }
log_step() { echo -e "${PURPLE}🚀 $1${NC}"; }

echo "⚡ Quick Production Deployment - Local Pulse WhatsApp Bot"
echo "===================================================="

start_time=$(date +%s)

log_step "Deploying to production..."
railway up

end_time=$(date +%s)
deployment_time=$((end_time - start_time))

log_success "🎉 Deployment completed in ${deployment_time}s!"

# Get service info
SERVICE_URL="https://localpulse-production.up.railway.app"

echo ""
echo "🎯 Quick Access:"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "🌐 Service URL: $SERVICE_URL"
echo "🔗 Health Check: $SERVICE_URL/health"
echo "📱 WhatsApp Webhook: $SERVICE_URL/webhook/whatsapp"
echo ""
echo "📊 Deployment Speed: ${deployment_time}s"
echo ""
echo "🔧 Quick Commands:"
echo "   View logs: railway logs"
echo "   Dashboard: railway open"
echo "   Variables: railway variables"
echo ""

# Quick health check
log_info "Testing deployment..."
sleep 2

if curl -s -f "$SERVICE_URL/health" >/dev/null 2>&1; then
    log_success "Service is healthy! 🎉"
    echo "Ready for WhatsApp messages!"
else
    echo "⚠️  Service may still be starting up..."
fi

echo ""
echo "🚀 Next: Send a test image to your WhatsApp sandbox number!"
