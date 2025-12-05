# Local Testing Guide - OAuth & Upload Feature

## Prerequisites

1. **Google Cloud OAuth Setup** (One-time setup)
   - Go to [Google Cloud Console](https://console.cloud.google.com/apis/credentials)
   - Select project: `localpulse-469114`
   - Find your OAuth 2.0 Client ID: `940133235587-f6kap5gtar53kc241qsc0257ovo47amk.apps.googleusercontent.com`
   - Click "Edit"
   - Under "Authorized redirect URIs", add:
     ```
     http://localhost:8000/auth/callback
     ```
   - Save changes

2. **Environment Variables** (for local testing)

   Create a `.env` file in the project root or export these variables:
   ```bash
   export SITE_URL="http://localhost:8000"
   export OAUTH_CLIENT_ID="940133235587-f6kap5gtar53kc241qsc0257ovo47amk.apps.googleusercontent.com"
   export OAUTH_CLIENT_SECRET="<your-secret-from-secret-manager>"
   export UPLOAD_ALLOWED_EMAILS='["your-email@gmail.com"]'
   export SECRET_KEY="<your-secret-key-from-secret-manager>"
   export INGESTION_API_URL="https://ingestion-api-940133235587.europe-west1.run.app"
   ```

   Or fetch secrets directly (they'll be auto-loaded from Secret Manager):
   ```bash
   # Secrets are automatically fetched from GCP Secret Manager if not in env
   # Just set SITE_URL for localhost:
   export SITE_URL="http://localhost:8000"
   ```

## Starting the Server

1. **Install dependencies** (if not already done):
   ```bash
   poetry install
   ```

2. **Start the frontend server**:
   ```bash
   cd apps/frontend
   ./start.sh
   ```

   This will:
   - Check/start Cloud SQL Proxy on port 5433
   - Start FastAPI server on http://localhost:8000

## Testing the OAuth Flow

1. **Open the website**:
   ```
   http://localhost:8000
   ```

2. **Click "Add Event"** button (in header or on landing page)

3. **You should see the auth modal** with a "Sign in with Google" button

4. **Click "Sign in with Google"**:
   - You'll be redirected to Google's OAuth consent screen
   - Sign in with an email that's in your `UPLOAD_ALLOWED_EMAILS` list
   - You'll be redirected back to `http://localhost:8000/auth/callback`
   - Then redirected to `http://localhost:8000/?upload=success`

5. **After authentication**, the modal should show the upload step

## Testing the Upload Flow

1. **After logging in**, you should see the upload panel

2. **Select a poster image**:
   - Click "Choose File" or drag & drop an image
   - Supported formats: JPG, PNG, GIF, WebP
   - Max size: ~10MB (check ingestion API limits)

3. **Click "Upload Poster"**:
   - You should see "Uploading..." progress
   - The file is forwarded to the ingestion API
   - Processing may take 30-60 seconds

4. **On success**, you'll see:
   - Success message
   - Event URL (clickable link)
   - Example: `http://localhost:8000/event/{poster_id}`

## Troubleshooting

### OAuth redirect error
- **Error**: "redirect_uri_mismatch"
- **Fix**: Make sure `http://localhost:8000/auth/callback` is added to Google Cloud Console OAuth redirect URIs

### Authentication fails
- Check that your email is in the `UPLOAD_ALLOWED_EMAILS` secret (JSON array format)
- Check server logs for error messages

### Upload fails
- Check that `INGESTION_API_URL` is correct
- Check ingestion API logs: `gcloud logs tail --service=ingestion-api --region=europe-west1`
- Verify the ingestion API is accessible: `curl https://ingestion-api-940133235587.europe-west1.run.app/api/v1/health`

### Database connection fails
- Ensure Cloud SQL Proxy is running: `lsof -i :5433`
- Check proxy logs: `tail /tmp/cloud-sql-proxy-frontend.log`
- Verify credentials: `gcloud auth application-default login`

### Session not persisting
- Check that `SECRET_KEY` is set (from Secret Manager)
- Clear browser cookies and try again

## Quick Test Commands

```bash
# Check if server is running
curl http://localhost:8000/health

# Check auth status (should return JSON)
curl http://localhost:8000/api/auth/status

# Check if Cloud SQL Proxy is running
lsof -i :5433

# View frontend logs (in terminal where you ran ./start.sh)
```

## Expected Flow

1. User clicks "Add Event" → Modal opens
2. User clicks "Sign in with Google" → Redirected to Google
3. User authorizes → Redirected back to `/auth/callback`
4. Callback checks email → Creates session → Redirects to `/?upload=success`
5. Modal shows upload step (user is authenticated)
6. User selects file → Clicks upload
7. File sent to ingestion API → Processing...
8. Success → Event URL displayed

