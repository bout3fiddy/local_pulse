# Production Deployment Guide

This guide explains how to deploy the Local Pulse WhatsApp bot to production using Railway. Railway provides fast deployment times (30 seconds - 2 minutes) and a streamlined developer experience.

## 🚀 Quick Start

### Prerequisites

1. **Railway Account**: Sign up at [railway.app](https://railway.app)
2. **Railway CLI**: Install with `curl -fsSL https://railway.app/install.sh | sh`
3. **Local Development Setup**: Complete local setup first with `./dev_local.sh`

### One-Command Deployment

```bash
# Deploy with environment setup
./deploy.sh --setup-env
```

This script will:

- ✅ Set up all environment variables from your `.env` file
- ✅ Configure GCP service account authentication
- ✅ Deploy to Railway
- ✅ Provide webhook URL for Twilio configuration

## 📋 Manual Setup (Step by Step)

### 1. Install and Authenticate

```bash
# Install Railway CLI
curl -fsSL https://railway.app/install.sh | sh

# Login to Railway
railway login

# Initialize project (if not done already)
railway init
```

### 2. Environment Variables Setup

Set these variables in your Railway dashboard or use the deployment script:

#### Required Variables:

- `GCP_PROJECT_ID` - Your Google Cloud Project ID
- `GCS_BUCKET_NAME` - Google Cloud Storage bucket name
- `TWILIO_ACCOUNT_SID` - Twilio Account SID
- `TWILIO_AUTH_TOKEN` - Twilio Auth Token
- `OPENROUTER_API_KEY` - OpenRouter API key for AI analysis
- `REPLICATE_API_KEY` - Replicate API key for poster detection

#### GCP Authentication (Railway Specific):

- `GOOGLE_APPLICATION_CREDENTIALS_JSON` - Your entire service account JSON key content

#### Optional Variables:

- `FIRESTORE_COLLECTION` - Firestore collection name (default: "events")
- `LOG_LEVEL` - Logging level (default: "INFO")

### 3. Deploy

```bash
# Quick deployment
railway up

# Or use the deployment script
./deploy_railway.sh --quick
```

### 4. Configure Twilio Webhook

After deployment:

1. Get your Railway service URL: `railway domain`
2. Go to [Twilio Console > WhatsApp > Sandbox](https://console.twilio.com/develop/sms/settings/whatsapp-sandbox)
3. Set webhook URL to: `https://your-app.railway.app/webhook/whatsapp`
4. Ensure HTTP method is set to POST

## 🔧 Configuration Files

### `railway.toml`

```toml
[deploy]
healthcheckPath = "/health"
healthcheckTimeout = 30
restartPolicyType = "ON_FAILURE"
restartPolicyMaxRetries = 3
```

### `Dockerfile`

The project includes a Railway-optimized Dockerfile that:

- ✅ Handles the `$PORT` environment variable correctly
- ✅ Sets up GCP authentication for Railway
- ✅ Includes proper health checks
- ✅ Uses Poetry for dependency management

## 🚀 Deployment Speed Comparison

| Platform         | Deployment Time     | Developer Experience            |
| ---------------- | ------------------- | ------------------------------- |
| **Railway**      | **30s - 2 minutes** | ✅ Git-based, instant rollbacks |
| Google Cloud Run | 10-15 minutes       | ❌ Complex build process        |

**Speed Improvement: ~85% faster deployment!**

## 💰 Cost Comparison

### Railway Costs (Monthly)

- **Free Tier**: 500 hours, $5 credit (sufficient for development)
- **Pro Plan**: $20/month (unlimited usage)

### Shared Service Costs (Both Platforms)

- OpenRouter API: $0.50-2.00
- Replicate API: $0.10-1.00
- GCP Storage: $0.01-0.10
- GCP Firestore: $0.01-0.50
- Twilio WhatsApp: $0.00 (sandbox free)

### Total Monthly Cost Estimates

- **Railway**: $20.62-23.60 (predictable, faster iteration)
- **Google Cloud Run**: $0.62-28.60 (variable, slower deployment)

## 🛠️ Development Workflow

### 1. Make Changes

```bash
# Edit your code
vim local_pulse/app/main.py
```

### 2. Deploy

```bash
# Quick deploy (30-120 seconds)
railway up

# Or with environment updates
./deploy_railway.sh --setup-env
```

### 3. Test

```bash
# Test health endpoint
curl https://your-app.railway.app/health

# Send test WhatsApp message to your sandbox number
```

### 4. Monitor

```bash
# View logs
railway logs

# Check deployment status
railway status

# Open dashboard
railway open
```

## 🔍 Monitoring and Debugging

### View Logs

```bash
# Recent logs
railway logs

# Build logs
railway logs --build

# Deployment logs
railway logs --deployment
```

### Health Check

- **Health Endpoint**: `https://your-app.railway.app/health`
- **Expected Response**: `{"status":"ok"}`
- **WhatsApp Webhook**: `https://your-app.railway.app/webhook/whatsapp`

### Common Issues

#### 1. Port Configuration Error

**Error**: `Invalid value for '--port': '$PORT' is not a valid integer`

**Solution**: The Dockerfile has been updated to handle this automatically.

#### 2. GCP Authentication Failed

**Error**: `Could not automatically determine credentials`

**Solution**:

1. Copy your service account JSON file content
2. Set `GOOGLE_APPLICATION_CREDENTIALS_JSON` in Railway dashboard
3. Redeploy

#### 3. Health Check Timeout

**Error**: `Healthcheck failed`

**Solution**:

1. Check logs: `railway logs`
2. Verify environment variables are set
3. Ensure GCP services are accessible

## 🔄 Rollback Strategy

### Quick Rollback

```bash
# View deployments
railway status

# Rollback to previous deployment
railway down
railway up [PREVIOUS_DEPLOYMENT_ID]
```

### Switch Back to Google Cloud Run

If Railway doesn't meet your needs:

1. Keep your existing `deploy_service_gcp.sh` script
2. All GCP resources (Storage, Firestore) remain unchanged
3. Simply redeploy to Cloud Run: `./deploy_service_gcp.sh`

## 📊 Success Metrics

### ✅ Deployment Success Criteria

- [ ] Health endpoint responds with `{"status":"ok"}`
- [ ] WhatsApp webhook responds to test messages
- [ ] GCP services (Storage, Firestore) are accessible
- [ ] Deployment time under 2 minutes
- [ ] Environment variables properly configured
- [ ] Error handling and logging work correctly

### 📈 Performance Benefits

- **85% faster deployment** (2 min vs 15 min)
- **Instant rollbacks** vs complex Cloud Run rollbacks
- **Git-based workflow** vs manual container builds
- **Predictable costs** vs variable usage-based pricing

## 🔗 Useful Links

- [Railway Dashboard](https://railway.com/project/3dffd132-ced9-424b-9063-5b5dfc5d1cc3)
- [Railway Documentation](https://docs.railway.app/)
- [Twilio WhatsApp Sandbox](https://console.twilio.com/develop/sms/settings/whatsapp-sandbox)
- [Local Development Guide](./local_development.md)
- [Manual Setup Guide](./manual_setup.md)

## 🆘 Support

If you encounter issues:

1. Check the logs: `railway logs`
2. Verify environment variables: `railway variables`
3. Test health endpoint: `curl https://your-app.railway.app/health`
4. Review this documentation for common solutions
5. Check the Railway dashboard for detailed error messages

---

**Migration Complete! 🎉**

You now have a Railway deployment that's **85% faster** than Google Cloud Run while maintaining full compatibility with your existing GCP services and local development workflow.
