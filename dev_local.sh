#!/bin/bash

# Local Pulse WhatsApp Bot - Local Development Environment
# This script sets up and runs the complete local development environment
# Usage: ./dev_local.sh

set -e  # Exit on any error

# Configuration
LOCAL_PORT=8080
NGROK_DOMAIN="localpulse-production.up.railway.app"  # Your static ngrok domain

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

echo "🏠 Starting Local Pulse WhatsApp Service - Local Development"
echo "================================================================"

# Function to check if a command exists
command_exists() {
    command -v "$1" >/dev/null 2>&1
}

# Function to check if a port is in use
port_in_use() {
    lsof -i :$1 >/dev/null 2>&1
}

# Step 1: Check prerequisites
log_step "Checking prerequisites..."

# Check Python
if ! command_exists python3; then
    log_error "Python 3 is not installed!"
    echo "Please install Python 3.9+ from: https://www.python.org/downloads/"
    exit 1
fi

# Check Poetry
if ! command_exists poetry; then
    log_error "Poetry is not installed!"
    echo "Install with: curl -sSL https://install.python-poetry.org | python3 -"
    exit 1
fi

# Check ngrok
if ! command_exists ngrok; then
    log_warning "ngrok is not installed!"
    echo "Install with:"
    echo "  macOS: brew install ngrok"
    echo "  Linux: https://ngrok.com/download"
    echo ""
    read -p "Continue without ngrok? (y/N): " -n 1 -r
    echo
    if [[ ! $REPLY =~ ^[Yy]$ ]]; then
        exit 1
    fi
    NGROK_AVAILABLE=false
else
    NGROK_AVAILABLE=true
fi

log_success "Prerequisites checked"

# Step 2: Check environment configuration
log_step "Validating environment configuration..."

if [ ! -f .env ]; then
    log_error ".env file not found!"
    echo ""
    echo "📝 Please create a .env file with your API keys."
    echo "   See docs/manual_setup.md for detailed setup instructions."
    echo ""
    echo "Required variables:"
    echo "- GCP_PROJECT_ID"
    echo "- GCS_BUCKET_NAME"
    echo "- TWILIO_ACCOUNT_SID"
    echo "- TWILIO_AUTH_TOKEN"
    echo "- OPENROUTER_API_KEY"
    echo "- REPLICATE_API_KEY"
    exit 1
fi

# Load and validate environment variables
source .env

# Validate required variables
missing_vars=()
[ -z "$GCP_PROJECT_ID" ] && missing_vars+=("GCP_PROJECT_ID")
[ -z "$GCS_BUCKET_NAME" ] && missing_vars+=("GCS_BUCKET_NAME")
[ -z "$TWILIO_ACCOUNT_SID" ] && missing_vars+=("TWILIO_ACCOUNT_SID")
[ -z "$TWILIO_AUTH_TOKEN" ] && missing_vars+=("TWILIO_AUTH_TOKEN")
[ -z "$OPENROUTER_API_KEY" ] && missing_vars+=("OPENROUTER_API_KEY")
[ -z "$REPLICATE_API_KEY" ] && missing_vars+=("REPLICATE_API_KEY")

if [ ${#missing_vars[@]} -gt 0 ]; then
    log_error "Missing required environment variables:"
    for var in "${missing_vars[@]}"; do
        echo "  - $var"
    done
    echo ""
    echo "Please update your .env file. See docs/manual_setup.md for help."
    exit 1
fi

# Check GCP authentication
if [ -z "$GOOGLE_APPLICATION_CREDENTIALS" ]; then
    # Try to auto-detect service account key in ./secrets/ directory
    if [ -d "./secrets" ]; then
        GCP_KEY=$(find ./secrets -name "*.json" -type f | head -n1)
        if [ -n "$GCP_KEY" ]; then
            log_info "Auto-detected GCP service account key: $GCP_KEY"
            export GOOGLE_APPLICATION_CREDENTIALS="$GCP_KEY"
        else
            log_warning "GOOGLE_APPLICATION_CREDENTIALS not set and no .json files found in ./secrets/"
            echo "Please set: export GOOGLE_APPLICATION_CREDENTIALS='/path/to/service-account-key.json'"
            echo "Or place your GCP service account key in ./secrets/ directory"
            exit 1
        fi
    else
        log_warning "GOOGLE_APPLICATION_CREDENTIALS not set and ./secrets/ directory not found"
        echo "Please either:"
        echo "  1. Set: export GOOGLE_APPLICATION_CREDENTIALS='/path/to/service-account-key.json'"
        echo "  2. Create ./secrets/ directory and place your GCP service account key there"
        echo "Or add it to your shell profile for persistence"
        exit 1
    fi
fi

if [ ! -f "$GOOGLE_APPLICATION_CREDENTIALS" ]; then
    log_error "GCP service account key file not found: $GOOGLE_APPLICATION_CREDENTIALS"
    echo "Please download your service account key from GCP Console"
    exit 1
fi

log_success "Environment configuration validated"

# Step 3: Install dependencies
log_step "Installing dependencies..."

# Check if dependencies need to be installed
if [ ! -d ".venv" ] || ! poetry run python -c "import local_pulse" 2>/dev/null; then
    log_info "Installing Python dependencies..."
    poetry install
    log_success "Dependencies installed"
else
    log_info "Dependencies already installed"
fi

# Step 4: Test API connectivity
log_step "Testing API connectivity..."

log_info "Testing environment variable loading..."
poetry run python3 -c "
import os
from dotenv import load_dotenv
load_dotenv()

# Test all required variables
vars_to_check = [
    'GCP_PROJECT_ID', 'GCS_BUCKET_NAME', 'TWILIO_ACCOUNT_SID', 
    'OPENROUTER_API_KEY', 'REPLICATE_API_KEY'
]

all_good = True
for var in vars_to_check:
    value = os.getenv(var)
    if value:
        print(f'✅ {var}: SET ({value[:10]}...)')
    else:
        print(f'❌ {var}: MISSING')
        all_good = False

if not all_good:
    exit(1)
print('🎉 All environment variables loaded successfully!')
"

if [ $? -ne 0 ]; then
    log_error "Environment variable loading failed"
    exit 1
fi

log_success "API connectivity tested"

# Step 5: Check port availability
log_step "Checking port availability..."

if port_in_use $LOCAL_PORT; then
    log_warning "Port $LOCAL_PORT is already in use"
    echo "Please stop the existing service or choose a different port"
    
    # Show what's using the port
    echo "Process using port $LOCAL_PORT:"
    lsof -i :$LOCAL_PORT
    
    read -p "Kill existing process and continue? (y/N): " -n 1 -r
    echo
    if [[ $REPLY =~ ^[Yy]$ ]]; then
        log_info "Stopping existing process on port $LOCAL_PORT..."
        lsof -ti :$LOCAL_PORT | xargs kill -9 2>/dev/null || true
        sleep 2
    else
        exit 1
    fi
fi

log_success "Port $LOCAL_PORT is available"

# Step 6: Start the application
log_step "Starting Local Pulse WhatsApp Service..."

echo ""
echo "🌟 Local Development Environment"
echo "================================"
echo "📍 Local URL: http://localhost:$LOCAL_PORT"
echo "🔗 Health Check: http://localhost:$LOCAL_PORT/health"
echo "📱 Webhook Endpoint: /webhook/whatsapp"
echo ""

# Function to start ngrok in background
start_ngrok() {
    if [ "$NGROK_AVAILABLE" = true ]; then
        log_info "Starting ngrok tunnel..."
        
        if [ -n "$NGROK_DOMAIN" ]; then
            # Use static domain if provided
            ngrok http --url="$NGROK_DOMAIN" $LOCAL_PORT > /dev/null 2>&1 &
            NGROK_PID=$!
            sleep 3  # Give ngrok time to start
            
            echo "🌐 Static ngrok URL: https://$NGROK_DOMAIN"
            echo "📱 Twilio Webhook: https://$NGROK_DOMAIN/webhook/whatsapp"
        else
            # Use dynamic domain
            ngrok http $LOCAL_PORT > /dev/null 2>&1 &
            NGROK_PID=$!
            sleep 3  # Give ngrok time to start
            
            # Get the public URL
            NGROK_URL=$(curl -s http://localhost:4040/api/tunnels | python3 -c "
import sys, json
try:
    data = json.load(sys.stdin)
    for tunnel in data['tunnels']:
        if tunnel['proto'] == 'https':
            print(tunnel['public_url'])
            break
except:
    pass
" 2>/dev/null)
            
            if [ -n "$NGROK_URL" ]; then
                echo "🌐 Dynamic ngrok URL: $NGROK_URL"
                echo "📱 Twilio Webhook: $NGROK_URL/webhook/whatsapp"
                echo ""
                log_warning "Remember to update your Twilio webhook URL!"
            else
                log_warning "Could not retrieve ngrok URL. Check manually at http://localhost:4040"
            fi
        fi
        
        echo ""
        log_info "ngrok tunnel started (PID: $NGROK_PID)"
    else
        log_warning "ngrok not available - webhook will not be accessible externally"
    fi
}

# Function to cleanup on exit
cleanup() {
    echo ""
    log_info "Shutting down services..."
    
    # Kill ngrok if it was started
    if [ -n "$NGROK_PID" ]; then
        kill $NGROK_PID 2>/dev/null || true
        log_info "Stopped ngrok tunnel"
    fi
    
    log_success "Cleanup completed"
    exit 0
}

# Set up signal handlers for cleanup
trap cleanup SIGINT SIGTERM

# Start ngrok first
start_ngrok

echo "📋 Development Instructions:"
echo "1. Send WhatsApp messages to your Twilio sandbox number"
echo "2. Watch logs below for real-time processing"
echo "3. Press Ctrl+C to stop all services"
echo "4. Deploy to production with: ./deploy.sh --setup-env"
echo "5. Production URL: https://localpulse-production.up.railway.app"
echo ""
echo "🔍 Logs:"
echo "========"

# Start the FastAPI application with hot reload
log_info "Starting FastAPI server with hot reload..."
poetry run uvicorn local_pulse.app.main:app \
    --reload \
    --host 0.0.0.0 \
    --port $LOCAL_PORT \
    --log-level info

# This line will only be reached if uvicorn exits
cleanup
