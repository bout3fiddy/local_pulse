# Local Development Setup

This guide explains how to set up the Local Pulse WhatsApp integration for local development and testing.

## Prerequisites

1. **Install Dependencies**: Run `poetry install` to install all required packages.

2. **Set Up GCP Authentication**:

   - Download your GCP service account JSON key from the Google Cloud Console
   - Set the environment variable: `export GOOGLE_APPLICATION_CREDENTIALS="/path/to/your/key.json"`

3. **Configure Environment Variables**:
   - Copy `.env.example` to `.env`
   - Fill in your actual API keys and configuration values

## Running the Application

1. **Start the FastAPI server**:

   ```bash
   poetry run uvicorn local_pulse.app.main:app --host 0.0.0.0 --port 8080
   ```

2. **Configure Twilio Tunneling**:
   - Install [ngrok](https://ngrok.com/download)
   - Expose the local server with ngrok: `ngrok http 8080`
   - Copy the public HTTPS URL from ngrok output
   - In your Twilio console, go to the WhatsApp Sandbox settings
   - Paste the ngrok URL into the "WHEN A MESSAGE COMES IN" webhook field, appending `/webhook/whatsapp`
   - Example webhook URL: `https://abc123.ngrok.io/webhook/whatsapp`

## Testing

Run the test suite to ensure everything is working:

```bash
poetry run pytest
```

## Development Workflow

1. Make code changes
2. Run tests: `poetry run pytest`
3. Test manually by sending images to your WhatsApp sandbox number
4. Check logs for processing status and any errors

## Troubleshooting

- **Authentication errors**: Verify your GCP service account key path and permissions
- **Webhook not receiving messages**: Check that ngrok is running and the webhook URL is correctly set in Twilio
- **Processing errors**: Check the application logs for detailed error messages
