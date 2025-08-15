# Telegram Bot Implementation

## Overview

The Event Poster Processing Pipeline includes a comprehensive Telegram bot interface that provides users with a conversational way to process event poster images. The bot integrates seamlessly with the existing FastAPI application and follows enterprise-grade security and architectural best practices.

## Architecture & Design Principles

### 🏗️ **Core Architecture**

#### **Webhook-Based Architecture** ✅

- **Secure webhook endpoint**: `/api/v1/telegram/webhook/{secret_token}`
- **Scalable**: Handles multiple concurrent users efficiently
- **Real-time**: Immediate response to user interactions
- **Reliable**: Built-in error handling and retry mechanisms

#### **Strict Decoupling** ✅

The bot is completely separate from the AI pipeline with clear responsibilities:

- **Bot Layer**: User communication, message handling, response formatting
- **Pipeline Layer**: Image processing, AI model interactions, data extraction
- **Clean Interface**: Bot calls pipeline via internal Python API

#### **Asynchronous Operations** ✅

- All network operations use `async/await`
- Non-blocking image downloads and processing
- Concurrent user handling
- Efficient resource utilization

### 🔐 **Security Implementation**

#### **Secret Token Validation**

```python
# Webhook endpoint validates secret token
if secret_token != settings.telegram_secret_token:
    raise HTTPException(status_code=403, detail="Invalid secret token")
```

#### **Secure Configuration**

- **Local Development**: Secrets stored in `.env` file (gitignored)
- **Production**: Secrets managed via Google Secret Manager
- **Validation**: Minimum 32-character secret tokens enforced

## Configuration & Setup

### 🔧 **Environment Variables**

#### **Required for Bot Operation**

```bash
# Bot token from @BotFather
TELEGRAM_BOT_TOKEN=your_telegram_bot_token_here

# Secure secret token (min 32 characters)
TELEGRAM_SECRET_TOKEN=your_secure_32_character_secret_token_here

# Public-facing webhook URL
BASE_WEBHOOK_URL=https://your-production-domain.com
```

#### **Complete .env Example**

```bash
# Application Environment
APP_ENV=local

# AI Pipeline Secrets
GOOGLE_API_KEY=your_google_api_key
REPLICATE_API_TOKEN=your_replicate_token
HUGGINGFACE_API_TOKEN=your_huggingface_token

# Telegram Bot Configuration
TELEGRAM_BOT_TOKEN=1234567890:ABCdefGHIjklMNOpqrSTUvwxyz
TELEGRAM_SECRET_TOKEN=abcd1234567890abcd1234567890abcd
BASE_WEBHOOK_URL=https://your-domain.com
```

### 🚀 **Production Setup**

#### **1. Create Telegram Bot**

```bash
# Message @BotFather on Telegram
/newbot
# Follow prompts to create bot
# Save the bot token
```

#### **2. Generate Secret Token**

```bash
# Generate secure 32+ character token
openssl rand -hex 32
# Result: abcd1234567890abcd1234567890abcd
```

#### **3. Store Secrets in Google Secret Manager**

```bash
# Store bot token
gcloud secrets create prod-telegram-bot-token --data-file=bot-token.txt

# Store secret token
gcloud secrets create prod-telegram-secret-token --data-file=secret-token.txt
```

#### **4. Configure Environment**

```bash
# Production environment variables
APP_ENV=production
BASE_WEBHOOK_URL=https://your-production-domain.com
GCP_PROJECT_ID=your-google-cloud-project
```

## API Endpoints

### 🔗 **Webhook Endpoint**

#### **POST `/api/v1/telegram/webhook/{secret_token}`**

- **Purpose**: Receives updates from Telegram servers
- **Security**: Validates secret token in URL path
- **Processing**: Routes updates to bot application
- **Response**: Empty 200 OK to acknowledge receipt

```python
# Example webhook URL
https://your-domain.com/api/v1/telegram/webhook/abcd1234567890abcd1234567890abcd
```

### 📊 **Management Endpoints**

#### **GET `/api/v1/telegram/webhook/status`**

- **Purpose**: Check webhook configuration status
- **Returns**: Configuration and connectivity information

#### **POST `/api/v1/telegram/webhook/test`**

- **Purpose**: Test webhook functionality
- **Returns**: Bot connectivity test results

## Bot Features & Commands

### 🤖 **Available Commands**

#### **`/start`** - Welcome Message

```
🎉 Welcome to the Event Poster Bot!

I can help you extract event information from poster images.
Just send me a photo of an event poster, and I'll analyze it to find:

📅 Event details (name, date, time)
🎭 Artists and performers
📍 Venue information
💰 Pricing details
🔗 Contact information

How to use:
1. Take a clear photo of an event poster
2. Send it to me as an image
3. Wait a few seconds for analysis
4. Get structured event information!

Ready? Send me your first poster image! 📸
```

#### **`/help`** - Detailed Instructions

- Usage instructions
- Tips for best results
- Supported formats
- Contact information

### 📸 **Image Processing Workflow**

#### **1. Image Reception**

```python
# User sends photo to bot
@MessageHandler(filters.PHOTO)
async def image_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    # Download highest resolution photo
    photo = update.message.photo[-1]
    image_buffer = await (await photo.get_file()).download_to_memory()
```

#### **2. Pipeline Processing**

```python
# Process through AI pipeline
pipeline = EventPosterPipeline()
result = await pipeline.process_image(image_bytes=image_buffer.getvalue())
```

#### **3. Response Formatting**

```python
# Format results for Telegram
formatted_message = format_events_for_telegram(result)
await update.message.reply_text(formatted_message, parse_mode=ParseMode.MARKDOWN_V2)
```

### 📝 **Response Format Example**

```
🎉 Found 1 event!

*Event:* Summer Music Festival 2025
*Venue:* Central Park
*Address:* Utrecht, Netherlands
*Date:* July 15, 2025 (2025-07-15)
*Time:* 19:00
*Artists:* The Local Band, DJ Example
*Categories:* music, outdoor
*Price:* €25.00
*Confidence:* 92.1%
*Language:* EN
```

## Implementation Details

### 🏗️ **File Structure**

```
app/
├── bots/
│   ├── __init__.py              # Package initialization
│   ├── telegram_bot.py          # Core bot logic and handlers
│   └── bot_utils.py             # Response formatting utilities
├── api/v1/
│   └── telegram_webhook.py      # Webhook endpoint
└── main.py                      # FastAPI integration
```

### 🔧 **Core Components**

#### **1. Bot Application (`telegram_bot.py`)**

```python
def setup_bot_application() -> Application:
    """Set up and configure the Telegram bot application."""
    application = (
        ApplicationBuilder()
        .token(settings.telegram_bot_token)
        .build()
    )

    # Register handlers
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(MessageHandler(filters.PHOTO, image_handler))

    return application
```

#### **2. Message Handlers**

- **`start_command`**: Welcome message and instructions
- **`help_command`**: Detailed help information
- **`image_handler`**: Main image processing logic
- **`text_handler`**: Guidance for text messages
- **`unknown_handler`**: Handle unknown commands

#### **3. Response Formatting (`bot_utils.py`)**

```python
def format_events_for_telegram(pipeline_result: Dict[str, Any]) -> str:
    """Format pipeline results for Telegram with MarkdownV2."""
    # Escape all dynamic content for MarkdownV2
    # Structure events in user-friendly format
    # Handle edge cases and missing data
```

#### **4. Webhook Endpoint (`telegram_webhook.py`)**

```python
@router.post("/webhook/{secret_token}")
async def telegram_webhook(secret_token: str, request: Request):
    """Secure webhook endpoint for Telegram updates."""
    # Validate secret token
    # Parse JSON update
    # Process through bot application
    # Return 200 OK
```

### 🔄 **Integration with Pipeline**

#### **Image Bytes Support**

The pipeline was enhanced to accept image bytes directly:

```python
# Pipeline method signature
async def process_image(
    self,
    image_path: Optional[str] = None,
    image_bytes: Optional[bytes] = None,
    user_id: Optional[str] = None
) -> Dict[str, Any]:
```

#### **Poster Detector Enhancement**

```python
# Enhanced poster detector
async def detect_posters(
    self,
    image_path: Optional[str] = None,
    image_bytes: Optional[bytes] = None,
    user_id: Optional[str] = None
) -> List[np.ndarray]:
```

## Error Handling & Resilience

### 🛡️ **Comprehensive Error Handling**

#### **1. Webhook Level**

```python
try:
    await application.process_update(update)
except Exception as e:
    logger.error(f"Error processing update: {e}")
    # Don't raise - return 200 to Telegram
```

#### **2. Handler Level**

```python
try:
    result = await pipeline.process_image(image_bytes=image_buffer.getvalue())
except Exception as e:
    await update.message.reply_text(
        "🤖 Oops! Something went wrong while analyzing your image. "
        "Please try again."
    )
```

#### **3. User-Friendly Messages**

- **No events found**: Helpful guidance for better photos
- **Processing errors**: Encouraging retry messages
- **Invalid input**: Clear instructions for correct usage

### 🔄 **Graceful Degradation**

- **Pipeline failures**: Bot continues to operate
- **Network issues**: Automatic retry mechanisms
- **Configuration errors**: Clear logging and fallbacks

## Monitoring & Observability

### 📊 **Logging & Metrics**

#### **Structured Logging**

```python
logger.info(f"Image received from user {user_id}, message {message_id}")
logger.info(f"Successfully processed and sent results to user {user_id}")
logger.error(f"Error in pipeline processing: {e}")
```

#### **Performance Tracking**

- Image processing time
- User interaction patterns
- Error rates and types
- Success/failure statistics

### 🔍 **LangSmith Integration**

All AI model interactions are automatically traced when LangSmith is enabled:

- Complete prompts and responses
- Processing times and token usage
- Error tracking and debugging context

## Testing & Validation

### 🧪 **Testing Strategy**

#### **Unit Tests**

- Message handler functionality
- Response formatting logic
- Error handling scenarios
- Configuration validation

#### **Integration Tests**

- End-to-end image processing
- Webhook security validation
- Pipeline integration
- Error recovery

#### **Manual Testing**

```bash
# Test configuration
APP_ENV=local TELEGRAM_BOT_TOKEN=test_token poetry run python -c "
from app.core.config import get_settings
settings = get_settings()
print(f'Bot enabled: {settings.telegram_bot_enabled}')
"
```

### ✅ **Validation Checklist**

#### **Security**

- ✅ Secret token validation working
- ✅ Webhook endpoint secured
- ✅ No secrets in logs or responses
- ✅ Input validation implemented

#### **Functionality**

- ✅ Commands respond correctly
- ✅ Image processing works end-to-end
- ✅ Error messages are user-friendly
- ✅ Response formatting is correct

#### **Performance**

- ✅ Async operations implemented
- ✅ Memory management for images
- ✅ Concurrent user handling
- ✅ Resource cleanup

## Deployment Guide

### 🚀 **Production Deployment**

#### **1. Infrastructure Setup**

- Deploy FastAPI application with webhook endpoint
- Configure HTTPS (required by Telegram)
- Set up load balancing if needed
- Configure monitoring and logging

#### **2. Bot Configuration**

```bash
# Set webhook URL with Telegram
curl -X POST "https://api.telegram.org/bot<YOUR_BOT_TOKEN>/setWebhook" \
  -H "Content-Type: application/json" \
  -d '{"url": "https://your-domain.com/api/v1/telegram/webhook/<SECRET_TOKEN>"}'
```

#### **3. Environment Variables**

```bash
# Production environment
export APP_ENV=production
export BASE_WEBHOOK_URL=https://your-production-domain.com
export GCP_PROJECT_ID=your-google-cloud-project
```

#### **4. Health Monitoring**

- Monitor webhook endpoint health
- Track bot response times
- Monitor error rates
- Set up alerting for failures

### 📈 **Scaling Considerations**

#### **Horizontal Scaling**

- Multiple FastAPI instances behind load balancer
- Shared webhook endpoint across instances
- Stateless bot handlers

#### **Performance Optimization**

- Image processing queue for high load
- Response caching where appropriate
- Resource pooling for AI models

## Troubleshooting

### 🔧 **Common Issues**

#### **1. Webhook Not Receiving Updates**

```bash
# Check webhook status
curl "https://api.telegram.org/bot<BOT_TOKEN>/getWebhookInfo"

# Verify webhook URL is accessible
curl -X POST "https://your-domain.com/api/v1/telegram/webhook/test"
```

#### **2. Authentication Errors**

- Verify bot token is correct
- Check secret token matches configuration
- Ensure environment variables are set

#### **3. Image Processing Failures**

- Check AI pipeline configuration
- Verify API keys are valid
- Monitor pipeline logs for errors

#### **4. Response Formatting Issues**

- Check MarkdownV2 escaping
- Verify message length limits
- Test with various event data formats

### 📋 **Debug Commands**

```bash
# Test bot configuration
poetry run python -c "from app.bots.telegram_bot import get_bot_application; print('✅' if get_bot_application() else '❌')"

# Test webhook endpoint
curl -X GET "https://your-domain.com/api/v1/telegram/webhook/status"

# Test pipeline integration
poetry run python -c "from app.pipeline import EventPosterPipeline; print('✅ Pipeline ready')"
```

## Best Practices

### 🏆 **Code Quality**

#### **1. Type Hints**

```python
async def image_handler(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Handle incoming photo messages with full type safety."""
```

#### **2. Error Handling**

```python
try:
    result = await pipeline.process_image(image_bytes=image_bytes)
except Exception as e:
    logger.error(f"Pipeline error: {e}")
    await send_error_message(update)
```

#### **3. Resource Management**

```python
# Proper cleanup of image buffers
image_buffer = BytesIO()
try:
    await photo_file.download_to_memory(image_buffer)
    # Process image
finally:
    image_buffer.close()  # Explicit cleanup
```

### 🔒 **Security Best Practices**

#### **1. Input Validation**

- Validate all incoming data
- Sanitize user inputs
- Check file types and sizes

#### **2. Rate Limiting**

- Implement user-based rate limiting
- Prevent abuse and spam
- Monitor unusual usage patterns

#### **3. Logging Security**

- Never log sensitive data
- Sanitize logs before output
- Use structured logging

### 🎯 **User Experience**

#### **1. Clear Communication**

- Provide immediate acknowledgment
- Show processing status
- Give helpful error messages

#### **2. Responsive Design**

- Fast response times
- Progress indicators
- Graceful error recovery

#### **3. Accessibility**

- Clear command descriptions
- Helpful examples
- Multiple language support

---

## Summary

The Telegram Bot implementation provides a **production-ready, secure, and scalable** interface for the Event Poster Processing Pipeline. It follows enterprise-grade architectural patterns and security best practices while maintaining excellent user experience and comprehensive error handling.

### ✅ **Key Achievements**

- **Webhook-based architecture** for scalability
- **Secure secret management** with validation
- **Comprehensive error handling** and user feedback
- **Full pipeline integration** with image bytes support
- **Production-ready deployment** configuration
- **Extensive documentation** and testing guidelines

The bot is ready for immediate deployment and can handle production workloads with proper monitoring and scaling configurations! 🚀🤖
