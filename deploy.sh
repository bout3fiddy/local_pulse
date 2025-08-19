#!/bin/bash

# Local Pulse WhatsApp Bot - Production Deployment Script
# Fast deployment with automatic environment setup
# Usage: ./deploy.sh [--setup-env] [--quick]

set -e  # Exit on any error

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
PURPLE='\033[0;35m'
NC='\033[0m' # No Color

# Logging functions
log_info() { echo -e "${BLUE}ℹ️  $1${NC}"; }
log_success() { echo -e "${GREEN}✅ $1${NC}"; }
log_warning() { echo -e "${YELLOW}⚠️  $1${NC}"; }
log_error() { echo -e "${RED}❌ $1${NC}"; }
log_step() { echo -e "${PURPLE}🚀 $1${NC}"; }

echo "🚀 Production Deployment for Local Pulse WhatsApp Bot"
echo "=================================================="

# Parse arguments
SETUP_ENV=false
QUICK_DEPLOY=false

for arg in "$@"; do
    case $arg in
        --setup-env)
            SETUP_ENV=true
            shift
            ;;
        --quick)
            QUICK_DEPLOY=true
            shift
            ;;
        *)
            log_error "Unknown argument: $arg"
            echo "Usage: $0 [--setup-env] [--quick]"
            echo "  --setup-env: Set up environment variables from local .env"
            echo "  --quick: Skip environment setup and deploy immediately"
            exit 1
            ;;
    esac
done

# Step 1: Check prerequisites
log_step "Checking prerequisites..."

# Check Railway CLI
if ! command -v railway >/dev/null 2>&1; then
    log_error "Railway CLI not found!"
    echo "Install with: curl -fsSL https://railway.app/install.sh | sh"
    exit 1
fi

# Check if logged in
if ! railway whoami >/dev/null 2>&1; then
    log_error "Not logged into Railway!"
    echo "Login with: railway login"
    exit 1
fi

# Check if we're in a Railway project
if ! railway status >/dev/null 2>&1; then
    log_warning "Not in a Railway project directory"
    echo "Initialize with: railway init"
    read -p "Initialize Railway project now? (y/N): " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        railway init
    else
        exit 1
    fi
fi

log_success "Prerequisites checked"

# Step 2: Environment setup (if requested)
if [ "$SETUP_ENV" = true ]; then
    log_step "Setting up environment variables..."
    
    if [ ! -f .env ]; then
        log_error ".env file not found!"
        echo "Please create a .env file with your configuration first."
        echo "See railway.env.example for required variables."
        exit 1
    fi
    
    # Load local .env file
    source .env
    
    # Required variables for Railway
    required_vars=(
        "GCP_PROJECT_ID"
        "GCS_BUCKET_NAME" 
        "TWILIO_ACCOUNT_SID"
        "TWILIO_AUTH_TOKEN"
        "OPENROUTER_API_KEY"
        "REPLICATE_API_KEY"
    )
    
    # Check for missing variables
    missing_vars=()
    for var in "${required_vars[@]}"; do
        if [ -z "${!var}" ]; then
            missing_vars+=("$var")
        fi
    done
    
    if [ ${#missing_vars[@]} -gt 0 ]; then
        log_error "Missing required environment variables in .env:"
        for var in "${missing_vars[@]}"; do
            echo "  - $var"
        done
        exit 1
    fi
    
    # Set environment variables in Railway
    log_info "Setting environment variables in Railway..."
    
    for var in "${required_vars[@]}"; do
        railway variables --set "$var=${!var}"
        log_info "✓ Set $var"
    done
    
    # Set optional variables if they exist
    [ -n "$FIRESTORE_COLLECTION" ] && railway variables --set "FIRESTORE_COLLECTION=$FIRESTORE_COLLECTION"
    [ -n "$LOG_LEVEL" ] && railway variables --set "LOG_LEVEL=$LOG_LEVEL"
    
    # Handle GCP service account authentication
    if [ -n "$GOOGLE_APPLICATION_CREDENTIALS" ] && [ -f "$GOOGLE_APPLICATION_CREDENTIALS" ]; then
        log_info "Setting up GCP service account authentication..."
        
        # Read the JSON file and set it as an environment variable
        GCP_JSON=$(cat "$GOOGLE_APPLICATION_CREDENTIALS" | tr -d '\n')
        railway variables --set "GOOGLE_APPLICATION_CREDENTIALS_JSON=$GCP_JSON"
        log_success "✓ GCP authentication configured"
    else
        log_warning "GOOGLE_APPLICATION_CREDENTIALS not found or file doesn't exist"
        echo "Please set up GCP authentication manually in Railway dashboard:"
        echo "1. Copy your service account JSON file content"
        echo "2. Add as GOOGLE_APPLICATION_CREDENTIALS_JSON variable"
    fi
    
    log_success "Environment variables configured"
    
elif [ "$QUICK_DEPLOY" = false ]; then
    log_warning "Skipping environment setup (use --setup-env to configure)"
    echo "Make sure your environment variables are set in Railway dashboard!"
fi

# Step 3: Deploy to Railway
log_step "Deploying to Railway..."

start_time=$(date +%s)

# Deploy using Railway
log_info "Starting Railway deployment..."
railway up --detach

# Wait for deployment to complete
log_info "Waiting for deployment to complete..."

# Get deployment status
deployment_successful=false
max_wait=300  # 5 minutes max wait
wait_time=0

while [ $wait_time -lt $max_wait ]; do
    if railway status | grep -q "SUCCESS"; then
        deployment_successful=true
        break
    elif railway status | grep -q "FAILED\|ERROR"; then
        log_error "Deployment failed!"
        railway logs
        exit 1
    fi
    
    sleep 10
    wait_time=$((wait_time + 10))
    log_info "Waiting... (${wait_time}s elapsed)"
done

if [ "$deployment_successful" = false ]; then
    log_error "Deployment timed out after ${max_wait}s"
    railway logs
    exit 1
fi

end_time=$(date +%s)
deployment_time=$((end_time - start_time))

log_success "🎉 Deployment completed in ${deployment_time}s!"

# Step 4: Get deployment information
log_step "Getting deployment information..."

# Get the service URL
SERVICE_URL=$(railway domain 2>/dev/null || echo "Not configured")

echo ""
echo "🎯 Deployment Results:"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "📍 Railway Project: $(railway status | grep "Project" | cut -d: -f2 | xargs)"

if [ "$SERVICE_URL" != "Not configured" ]; then
    echo "🌐 Service URL: $SERVICE_URL"
    echo "🔗 Health Check: $SERVICE_URL/health"
    echo "📱 WhatsApp Webhook: $SERVICE_URL/webhook/whatsapp"
else
    echo "🌐 Service URL: Not configured (add custom domain in Railway dashboard)"
    echo "📱 Use Railway-provided URL for Twilio webhook"
fi

echo ""
echo "🔧 Next Steps:"
echo "1. Copy the service URL above"
echo "2. Go to Twilio Console > WhatsApp > Sandbox Settings"
echo "3. Set webhook URL to: [SERVICE_URL]/webhook/whatsapp"
echo "4. Test by sending an image to your WhatsApp sandbox number"
echo ""
echo "📊 Deployment Speed Comparison:"
echo "   Railway: ${deployment_time}s (this deployment)"
echo "   GCP Cloud Run: ~600-900s (10-15 minutes)"
echo "   Speed improvement: $(( (600 - deployment_time) * 100 / 600 ))% faster!"

# Step 5: Quick health check
if [ "$SERVICE_URL" != "Not configured" ]; then
    log_info "Testing deployment health..."
    
    sleep 5  # Give the service a moment to start
    
    if curl -s -f "$SERVICE_URL/health" >/dev/null 2>&1; then
        log_success "Service is healthy and responding!"
    else
        log_warning "Service may still be starting up. Check Railway dashboard for logs."
    fi
fi

echo ""
echo "🚀 Railway Dashboard: https://railway.app/project/$(railway status | grep "Project ID" | cut -d: -f2 | xargs)"
echo "📊 View Logs: railway logs"
echo "🔄 Redeploy: railway up"
echo ""
echo "🎉 Ready for production traffic!"
