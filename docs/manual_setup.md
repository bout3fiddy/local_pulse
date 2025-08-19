# Manual Setup Guide

This guide provides step-by-step instructions for setting up all required services for the Local Pulse WhatsApp bot. Complete these steps before running the application locally (`./dev_local.sh`) or deploying to production (`./deploy.sh`).

## 📋 Overview

You'll need to set up accounts and API keys for these services:

- **Google Cloud Platform (GCP)** - Storage and database
- **OpenRouter** - Multimodal AI analysis
- **Replicate** - Poster detection with YOLO/DINO models
- **Twilio** - WhatsApp messaging integration
- **ngrok** - Local development tunneling (development only)

## 🔧 Service Setup

### 1. Google Cloud Platform (GCP)

#### 1.1 Create GCP Project

1. Go to [Google Cloud Console](https://console.cloud.google.com/)
2. Click "New Project" or use the project selector
3. Enter project name (e.g., "local-pulse-production")
4. Note your **Project ID** (e.g., `local-pulse-123456`)

#### 1.2 Enable Required APIs

```bash
# Set your project
gcloud config set project YOUR_PROJECT_ID

# Enable required APIs
gcloud services enable storage.googleapis.com
gcloud services enable firestore.googleapis.com
```

#### 1.3 Create Service Account

1. Go to **IAM & Admin** → **Service Accounts**
2. Click **"Create Service Account"**
3. Name: `local-pulse-service`
4. Grant these roles:
   - Storage Admin
   - Firestore User
5. Create and download the **JSON key file**
6. Save as `service-account-key.json` (keep secure!)

#### 1.4 Create GCS Bucket

```bash
# Create bucket for image storage (globally unique name)
gsutil mb gs://YOUR_PROJECT_ID-images

# Set public access for image serving
gsutil iam ch allUsers:objectViewer gs://YOUR_PROJECT_ID-images
```

#### 1.5 Initialize Firestore

1. Go to **Firestore** in GCP Console
2. Click **"Create database"**
3. Choose **"Firestore Native mode"**
4. Select region (e.g., `us-central1`)
5. Use **"Start in production mode"**

**Your GCP values:**

```
GCP_PROJECT_ID=your-project-id
GCS_BUCKET_NAME=your-project-id-images
GOOGLE_APPLICATION_CREDENTIALS=/path/to/service-account-key.json
```

### 2. OpenRouter (AI Analysis)

#### 2.1 Create Account

1. Go to [OpenRouter.ai](https://openrouter.ai/)
2. Click **"Sign Up"** (can use GitHub/Google)
3. Verify your email

#### 2.2 Get API Key

1. Go to [API Keys](https://openrouter.ai/keys)
2. Click **"Create Key"**
3. Name: `local-pulse-production`
4. Copy the API key (starts with `sk-or-v1-...`)

#### 2.3 Add Credits (Optional)

1. Go to [Credits](https://openrouter.ai/credits)
2. Add $5-10 for testing (goes a long way)
3. **Cost estimate**: ~$0.01-0.05 per poster analysis

**Your OpenRouter values:**

```
OPENROUTER_API_KEY=sk-or-v1-your-key-here
```

### 3. Replicate (Poster Detection)

#### 3.1 Create Account

1. Go to [Replicate.com](https://replicate.com/)
2. Click **"Sign up"** (can use GitHub)
3. Verify your email

#### 3.2 Get API Token

1. Go to [Account Settings](https://replicate.com/account/api-tokens)
2. Click **"Create token"**
3. Name: `local-pulse-production`
4. Copy the token (starts with `r8_...`)

#### 3.3 Add Credits

1. Go to [Billing](https://replicate.com/account/billing)
2. Add $5-10 for testing
3. **Cost estimate**: ~$0.001-0.01 per poster detection

**Your Replicate values:**

```
REPLICATE_API_KEY=r8_your-token-here
```

### 4. Twilio (WhatsApp Integration)

#### 4.1 Create Account

1. Go to [Twilio.com](https://www.twilio.com/)
2. Click **"Sign up"** and verify phone/email
3. Complete the registration process

#### 4.2 Get Account Credentials

1. Go to [Twilio Console](https://console.twilio.com/)
2. Find your **Account SID** and **Auth Token** on the dashboard
3. Copy both values

#### 4.3 Set Up WhatsApp Sandbox (Development)

1. Go to **Develop** → **Messaging** → **Try it out** → **Send a WhatsApp message**
2. Note the **sandbox phone number** (e.g., `+1 415 523 8886`)
3. Note the **join code** (e.g., `join neighbor-brave`)
4. **From your personal WhatsApp**: Send the join code to the sandbox number
5. You'll receive a confirmation message

#### 4.4 Configure Webhook (Later)

- You'll set this up after deploying or running locally
- Webhook URL will be: `https://your-domain.com/webhook/whatsapp`

**Your Twilio values:**

```
TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_AUTH_TOKEN=your-auth-token-here
```

### 5. ngrok (Local Development)

#### 5.1 Create Account

1. Go to [ngrok.com](https://ngrok.com/)
2. Click **"Sign up"** (free account)
3. Verify your email

#### 5.2 Install ngrok

```bash
# macOS
brew install ngrok

# Linux
curl -s https://ngrok-agent.s3.amazonaws.com/ngrok.asc | sudo tee /etc/apt/trusted.gpg.d/ngrok.asc >/dev/null
echo "deb https://ngrok-agent.s3.amazonaws.com buster main" | sudo tee /etc/apt/sources.list.d/ngrok.list
sudo apt update && sudo apt install ngrok
```

#### 5.3 Authenticate

1. Go to [ngrok dashboard](https://dashboard.ngrok.com/get-started/your-authtoken)
2. Copy your authtoken
3. Run: `ngrok config add-authtoken YOUR_AUTHTOKEN`

#### 5.4 Get Static Domain (Recommended for Development)

1. In ngrok dashboard, go to **Domains**
2. Create a free static domain
3. Note the domain name (e.g., `deciding-daily-eft.ngrok-free.app`)
4. Update `run_service_local.sh` with your domain:
   ```bash
   NGROK_DOMAIN="your-static-domain.ngrok-free.app"
   ```

**Benefits of static domain:**

- ✅ **Set webhook once** - Never update Twilio again
- ✅ **Persistent development** - Same URL across sessions
- ✅ **Team sharing** - Consistent endpoint for collaboration

**Your ngrok values:**

```
NGROK_DOMAIN=your-static-domain.ngrok-free.app
```

## 📝 Environment Configuration

### Create .env File

Create a `.env` file in your project root with all the values:

```bash
# Google Cloud Platform
GCP_PROJECT_ID=your-project-id
GCS_BUCKET_NAME=your-project-id-images
FIRESTORE_COLLECTION=events

# Twilio WhatsApp
TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
TWILIO_AUTH_TOKEN=your-twilio-auth-token

# AI Services
OPENROUTER_API_KEY=sk-or-v1-your-openrouter-key
REPLICATE_API_KEY=r8_your-replicate-token
```

### Set GCP Authentication

```bash
# Export the service account key path
export GOOGLE_APPLICATION_CREDENTIALS="/path/to/your/service-account-key.json"

# Add to your shell profile for persistence
echo 'export GOOGLE_APPLICATION_CREDENTIALS="/path/to/your/service-account-key.json"' >> ~/.zshrc
```

## 🧪 Verification

### Test GCP Access

```bash
# Test Firestore
gcloud firestore databases list

# Test Storage
gsutil ls gs://your-project-id-images
```

### Test API Keys

```bash
# Test environment loading
poetry run python3 -c "
import os
from dotenv import load_dotenv
load_dotenv()
print('✅ OPENROUTER_API_KEY:', 'SET' if os.getenv('OPENROUTER_API_KEY') else 'MISSING')
print('✅ REPLICATE_API_KEY:', 'SET' if os.getenv('REPLICATE_API_KEY') else 'MISSING')
print('✅ TWILIO_ACCOUNT_SID:', 'SET' if os.getenv('TWILIO_ACCOUNT_SID') else 'MISSING')
"
```

## 💰 Cost Estimates

**Monthly costs for moderate usage (100 posters/month):**

| Service       | Cost           | Usage               |
| ------------- | -------------- | ------------------- |
| OpenRouter    | $0.50-2.00     | AI analysis         |
| Replicate     | $0.10-1.00     | Poster detection    |
| GCP Storage   | $0.01-0.10     | Image storage       |
| GCP Firestore | $0.01-0.50     | Database            |
| GCP Cloud Run | $0.00-5.00     | Hosting (free tier) |
| Twilio        | $0.00          | Sandbox (free)      |
| ngrok         | $0.00          | Free tier           |
| **Total**     | **$0.62-8.60** | **Per month**       |

## 🔐 Security Notes

- **Never commit** `.env` files to Git
- **Rotate API keys** regularly
- **Use least-privilege** IAM roles
- **Monitor usage** and set billing alerts
- **Keep service account keys** secure

## 📞 Support

If you encounter issues:

- **GCP**: [Google Cloud Support](https://cloud.google.com/support)
- **OpenRouter**: [Discord Community](https://discord.gg/openrouter)
- **Replicate**: [Documentation](https://replicate.com/docs)
- **Twilio**: [Support Center](https://support.twilio.com/)
- **ngrok**: [Documentation](https://ngrok.com/docs)

## ✅ Next Steps

After completing this setup:

1. Follow the [Local Development Guide](local_development.md) for testing
2. Use the [Deployment Guide](deployment.md) for production deployment
3. Test with the WhatsApp sandbox before going live

---

**Estimated setup time**: 30-45 minutes  
**Prerequisites**: Credit card for GCP/OpenRouter/Replicate (minimal charges)
