# Local Development Setup

This guide explains how to set up the Local Pulse WhatsApp bot for local development and testing. Local development uses your own machine with ngrok tunneling, while production runs on Railway.

## Prerequisites

1. **Install Dependencies**: Run `poetry install` to install all required packages.

2. **Set Up GCP Authentication**:

   - Download your GCP service account JSON key from the Google Cloud Console
   - Set the environment variable: `export GOOGLE_APPLICATION_CREDENTIALS="/path/to/your/key.json"`

3. **Configure Environment Variables**:
   - Copy `.env.example` to `.env`
   - Fill in your actual API keys and configuration values

## Running the Application

1. **Start the complete development environment**:

   ```bash
   ./dev_local.sh
   ```

   This script automatically handles all setup including FastAPI server, ngrok tunnel, and environment validation.

2. **Configure Twilio Webhook**:
   - The development script automatically sets up ngrok tunneling
   - Use the provided webhook URL in your Twilio WhatsApp Sandbox settings
   - Set webhook URL to: `https://localpulse-production.up.railway.app/webhook/whatsapp`
   - The script provides the exact URL to use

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
