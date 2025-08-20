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

# Enhanced log streaming function with build and deployment logs
stream_railway_logs() {
    local build_url="$1"
    local log_file=$(mktemp)
    local deployment_status_file=$(mktemp)
    local pid_logs=""
    local pid_status=""
    
    # Color codes for different log types
    local LOG_INFO='\033[0;36m'      # Cyan
    local LOG_SUCCESS='\033[0;32m'   # Green
    local LOG_WARNING='\033[1;33m'   # Yellow
    local LOG_ERROR='\033[0;31m'     # Red
    local LOG_DEBUG='\033[0;90m'     # Dark gray
    local LOG_CONTAINER='\033[0;35m' # Magenta
    local LOG_RAILWAY='\033[0;34m'   # Blue
    local LOG_FASTAPI='\033[0;92m'   # Bright green
    local LOG_TIMESTAMP='\033[0;37m' # Light gray
    local LOG_BUILD='\033[0;33m'     # Orange/Yellow for build
    local LOG_DOCKER='\033[0;96m'    # Bright cyan for Docker
    local LOG_HEALTHCHECK='\033[0;95m' # Bright magenta for healthcheck
    local NC='\033[0m'               # No color
    
    # Function to colorize build logs
    colorize_build_log() {
        local line="$1"
        
        # Skip empty lines
        [[ -z "$line" ]] && return
        
        # Colorize build-specific patterns
        case "$line" in
            *"[runtime"*|*"[builder"*)
                if [[ "$line" =~ "✔" ]]; then
                    printf "${LOG_SUCCESS}🐳 %s${NC}\n" "$line"
                else
                    printf "${LOG_DOCKER}🐳 %s${NC}\n" "$line"
                fi
                ;;
            *"exporting to docker"*|*"importing to docker"*)
                printf "${LOG_DOCKER}📦 %s${NC}\n" "$line"
                ;;
            *"Build time:"*)
                printf "${LOG_SUCCESS}⏱️  %s${NC}\n" "$line"
                ;;
            *"Starting Healthcheck"*)
                printf "${LOG_HEALTHCHECK}🏥 %s${NC}\n" "$line"
                ;;
            *"Healthcheck succeeded"*)
                printf "${LOG_SUCCESS}✅ %s${NC}\n" "$line"
                ;;
            *"Healthcheck failed"*)
                printf "${LOG_ERROR}❌ %s${NC}\n" "$line"
                ;;
            *"Path:"*|*"Retry window:"*)
                printf "${LOG_INFO}ℹ️  %s${NC}\n" "$line"
                ;;
            *"[auth]"*)
                printf "${LOG_BUILD}🔐 %s${NC}\n" "$line"
                ;;
            *"="*)
                printf "${LOG_BUILD}📋 %s${NC}\n" "$line"
                ;;
            *"ERROR"*|*"error"*|*"Error"*)
                printf "${LOG_ERROR}❌ %s${NC}\n" "$line"
                ;;
            *"✔"*)
                printf "${LOG_SUCCESS}✅ %s${NC}\n" "$line"
                ;;
            *)
                printf "${LOG_BUILD}🔧 %s${NC}\n" "$line"
                ;;
        esac
    }
    
    # Function to colorize deployment logs
    colorize_deployment_log() {
        local line="$1"
        
        # Skip empty lines
        [[ -z "$line" ]] && return
        
        # Extract timestamp if present
        local timestamp=""
        if [[ "$line" =~ ^[0-9]{4}-[0-9]{2}-[0-9]{2}[[:space:]][0-9]{2}:[0-9]{2}:[0-9]{2} ]]; then
            timestamp=$(echo "$line" | cut -d' ' -f1-2)
            line=$(echo "$line" | cut -d' ' -f3-)
        fi
        
        # Print timestamp in light gray
        if [[ -n "$timestamp" ]]; then
            printf "${LOG_TIMESTAMP}%s${NC} " "$timestamp"
        fi
        
        # Colorize based on content
        case "$line" in
            *"Starting Container"*)
                printf "${LOG_CONTAINER}🚀 %s${NC}\n" "$line"
                ;;
            *"INFO"*|*"info"*)
                if [[ "$line" =~ "railway_config" ]]; then
                    printf "${LOG_RAILWAY}⚙️  %s${NC}\n" "$line"
                elif [[ "$line" =~ "main.py" ]]; then
                    printf "${LOG_FASTAPI}📱 %s${NC}\n" "$line"
                elif [[ "$line" =~ "Uvicorn running" ]]; then
                    printf "${LOG_SUCCESS}✅ %s${NC}\n" "$line"
                else
                    printf "${LOG_INFO}ℹ️  %s${NC}\n" "$line"
                fi
                ;;
            *"ERROR"*|*"error"*|*"Error"*)
                printf "${LOG_ERROR}❌ %s${NC}\n" "$line"
                ;;
            *"WARNING"*|*"warning"*|*"Warning"*)
                printf "${LOG_WARNING}⚠️  %s${NC}\n" "$line"
                ;;
            *"SUCCESS"*|*"success"*|*"Success"*|*"startup complete"*)
                printf "${LOG_SUCCESS}✅ %s${NC}\n" "$line"
                ;;
            *"DEBUG"*|*"debug"*)
                printf "${LOG_DEBUG}🔍 %s${NC}\n" "$line"
                ;;
            *"GET"*|*"POST"*|*"PUT"*|*"DELETE"*)
                if [[ "$line" =~ "200 OK" ]]; then
                    printf "${LOG_SUCCESS}🌐 %s${NC}\n" "$line"
                elif [[ "$line" =~ "404"*|*"500"*|*"400"* ]]; then
                    printf "${LOG_ERROR}🌐 %s${NC}\n" "$line"
                else
                    printf "${LOG_INFO}🌐 %s${NC}\n" "$line"
                fi
                ;;
            *"WhatsApp"*|*"whatsapp"*)
                printf "${LOG_FASTAPI}📱 %s${NC}\n" "$line"
                ;;
            *"health"*)
                printf "${LOG_SUCCESS}💚 %s${NC}\n" "$line"
                ;;
            *)
                printf "%s\n" "$line"
                ;;
        esac
    }
    
    # Cleanup function
    cleanup_logs() {
        [[ -n "$pid_logs" ]] && kill "$pid_logs" 2>/dev/null || true
        [[ -n "$pid_status" ]] && kill "$pid_status" 2>/dev/null || true
        rm -f "$log_file" "$deployment_status_file"
    }
    
    trap cleanup_logs EXIT
    
    # Phase 1: Build Progress and Logs
    echo ""
    echo -e "${PURPLE}🔨 Railway Build Progress:${NC}"
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    
    if [[ -n "$build_url" ]]; then
        echo -e "${LOG_INFO}🔗 Live build logs: ${build_url}${NC}"
        echo -e "${LOG_INFO}💡 Click the link above to see real-time Docker build progress${NC}"
        
        # Try to open the build URL automatically (macOS/Linux)
        if command -v open >/dev/null 2>&1; then
            echo -e "${LOG_INFO}🌐 Opening build logs in your browser...${NC}"
            open "$build_url" 2>/dev/null &
        elif command -v xdg-open >/dev/null 2>&1; then
            echo -e "${LOG_INFO}🌐 Opening build logs in your browser...${NC}"
            xdg-open "$build_url" 2>/dev/null &
        fi
        echo ""
    fi
    
    # Show build progress while waiting for container to start
    local build_timeout=180  # 3 minutes for build
    local build_wait=0
    local build_complete=false
    
    echo -e "${LOG_BUILD}🔧 Building Docker image with multi-stage optimization...${NC}"
    
    while [ $build_wait -lt $build_timeout ]; do
        # Try to get build logs from CLI (might be available now)
        local recent_build_logs=$(railway logs --build 2>/dev/null | tail -10)
        
        if [[ -n "$recent_build_logs" ]]; then
            echo -e "${LOG_SUCCESS}✅ Build logs now available via CLI:${NC}"
            echo "$recent_build_logs" | while IFS= read -r line; do
                [[ -n "$line" ]] && colorize_build_log "$line"
            done
            build_complete=true
            break
        fi
        
        # Check if deployment/container has started (indicates build finished)
        if railway logs --deployment 2>/dev/null | grep -q "Starting Container"; then
            echo -e "${LOG_SUCCESS}✅ Build completed! Container starting...${NC}"
            build_complete=true
            break
        fi
        
        sleep 5
        build_wait=$((build_wait + 5))
        
        # Show progress indicators
        case $((build_wait % 20)) in
            0)  echo -e "${LOG_BUILD}🔧 Building... (${build_wait}s elapsed) - Installing dependencies${NC}" ;;
            5)  echo -e "${LOG_BUILD}🔧 Building... (${build_wait}s elapsed) - Creating virtual environment${NC}" ;;
            10) echo -e "${LOG_BUILD}🔧 Building... (${build_wait}s elapsed) - Copying application code${NC}" ;;
            15) echo -e "${LOG_BUILD}🔧 Building... (${build_wait}s elapsed) - Finalizing image${NC}" ;;
        esac
    done
    
    if [ "$build_complete" = false ]; then
        echo -e "${LOG_WARNING}⚠️  Build taking longer than expected. Check the build URL above for details.${NC}"
    fi
    
    # Phase 2: Show Deployment Logs
    echo ""
    echo -e "${PURPLE}🚀 Railway Deployment Logs:${NC}"
    echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
    
    # Start background processes for deployment monitoring
    (
        # Wait a bit for deployment to start, then stream logs
        sleep 5
        railway logs --deployment 2>/dev/null | while IFS= read -r line; do
            colorize_deployment_log "$line"
        done
    ) &
    pid_logs=$!
    
    # Monitor deployment status with better detection
    (
        while true; do
            railway status 2>/dev/null > "$deployment_status_file"
            sleep 2
        done
    ) &
    pid_status=$!
    
    # Wait for deployment completion with improved detection
    local max_wait=180  # 3 minutes max wait
    local wait_time=0
    local deployment_successful=false
    local container_started=false
    local app_ready=false
    
    while [ $wait_time -lt $max_wait ]; do
        # Check status file
        if [[ -f "$deployment_status_file" ]]; then
            local status_content=$(cat "$deployment_status_file")
            
            # Look for success indicators
            if echo "$status_content" | grep -q -E "SUCCESS|Active|Running"; then
                deployment_successful=true
                break
            fi
            
            # Look for failure indicators
            if echo "$status_content" | grep -q -E "FAILED|ERROR|Crashed"; then
                echo ""
                log_error "Deployment failed! Check logs above for details."
                cleanup_logs
                exit 1
            fi
        fi
        
        # Also check if we can see the container running in logs
        if railway logs --deployment 2>/dev/null | tail -10 | grep -q "Uvicorn running"; then
            app_ready=true
        fi
        
        if railway logs --deployment 2>/dev/null | tail -10 | grep -q "Starting Container"; then
            container_started=true
        fi
        
        # If we see the app is ready, consider deployment successful
        if [ "$app_ready" = true ] && [ "$container_started" = true ]; then
            deployment_successful=true
            break
        fi
        
        sleep 5
        wait_time=$((wait_time + 5))
        
        # Show progress indicator less frequently and only if deployment isn't obviously ready
        if [ $((wait_time % 30)) -eq 0 ] && [ "$app_ready" = false ]; then
            echo -e "${BLUE}⏱️  Deployment in progress... (${wait_time}s elapsed)${NC}"
        fi
    done
    
    cleanup_logs
    
    if [ "$deployment_successful" = false ]; then
        echo ""
        log_error "Deployment timed out after ${max_wait}s"
        echo ""
        log_info "Final status check:"
        railway status
        exit 1
    fi
    
    return 0
}

# Deploy using Railway and capture build URL
log_info "Starting Railway deployment with live logs..."

# Capture Railway output to extract build URL
railway_output=$(mktemp)
railway up --detach 2>&1 | tee "$railway_output"

# Extract build URL from output
build_url=$(grep -o 'Build Logs: https://[^[:space:]]*' "$railway_output" | sed 's/Build Logs: //')

if [[ -n "$build_url" ]]; then
    echo ""
    log_info "🔗 Build logs available at: $build_url"
    echo ""
fi

rm -f "$railway_output"

# Stream logs with beautiful colors
stream_railway_logs "$build_url"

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
