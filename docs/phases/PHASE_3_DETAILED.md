# Phase 3: Messaging Integration - Detailed Execution Guide

**Goal:** Enable users to submit posters via WhatsApp and Telegram

**Prerequisites:**

- ✅ Phase 2 complete (API deployed on Railway with public URL)
- ✅ Twilio account (for WhatsApp)
- ✅ Telegram account (for Telegram bot)

**Reference:** See [PRODUCTION_ARCHITECTURE.md](../PRODUCTION_ARCHITECTURE.md) - Component 1: Messaging Integration Layer

---

## Part A: WhatsApp Integration (3-4 hours)

### Step 3A.1: Set Up Twilio WhatsApp (15 min)

**Create Twilio account:**

1. Go to https://www.twilio.com/try-twilio
2. Sign up (free trial includes WhatsApp sandbox)
3. Verify phone number

**Enable WhatsApp sandbox:**

1. Console → Messaging → Try it out → Send a WhatsApp message
2. Follow instructions to join sandbox
3. Note your sandbox number: `+1 415 123 4567`

**Get credentials:**

```bash
# From Twilio Console → Account → API keys
TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxx
TWILIO_AUTH_TOKEN=your_auth_token
TWILIO_WHATSAPP_NUMBER=whatsapp:+14155238886
```

**Add to Railway environment:**

```bash
railway variables set TWILIO_ACCOUNT_SID="ACxxxxx"
railway variables set TWILIO_AUTH_TOKEN="your_token"
railway variables set TWILIO_WHATSAPP_NUMBER="whatsapp:+14155238886"
```

### Step 3A.2: Add Twilio Dependencies (2 min)

```bash
poetry add twilio aiohttp
```

### Step 3A.3: Create WhatsApp Webhook Handler (30 min)

**File:** `apps/ingestion_api/whatsapp.py`

**Code:**

```python
"""
WhatsApp Webhook Handler

Purpose:
    Handle incoming WhatsApp messages from Twilio, download images,
    and forward to ingestion pipeline.
"""

import logging
import os
import tempfile
from typing import Optional

import aiohttp
from fastapi import APIRouter, Depends, Form, HTTPException
from twilio.rest import Client

from apps.ingestion_api.dependencies import get_ingestion_pipeline
from de_onderbuik.ingest_poster import PosterIngestionPipeline

logger = logging.getLogger(__name__)

router = APIRouter()

# Initialize Twilio client
def get_twilio_client() -> Client:
    """Get Twilio client for sending messages."""
    account_sid = os.getenv('TWILIO_ACCOUNT_SID')
    auth_token = os.getenv('TWILIO_AUTH_TOKEN')

    if not account_sid or not auth_token:
        raise HTTPException(
            status_code=500,
            detail="Twilio credentials not configured"
        )

    return Client(account_sid, auth_token)


async def download_image(url: str, auth: Optional[tuple] = None) -> str:
    """
    Download image from Twilio URL to temp file.

    @param url: Twilio media URL
    @param auth: Optional (account_sid, auth_token) for authentication
    @return: Path to downloaded file
    """
    async with aiohttp.ClientSession() as session:
        kwargs = {}
        if auth:
            kwargs['auth'] = aiohttp.BasicAuth(auth[0], auth[1])

        async with session.get(url, **kwargs) as response:
            if response.status != 200:
                raise HTTPException(
                    status_code=400,
                    detail=f"Failed to download image: {response.status}"
                )

            # Create temp file
            suffix = '.jpg'
            if 'content-type' in response.headers:
                content_type = response.headers['content-type']
                if 'png' in content_type:
                    suffix = '.png'

            temp_file = tempfile.NamedTemporaryFile(
                delete=False,
                suffix=suffix,
                dir='/tmp'
            )

            # Write image data
            temp_file.write(await response.read())
            temp_file.close()

            logger.info(f"📥 Downloaded image: {temp_file.name}")
            return temp_file.name


async def send_whatsapp_message(to: str, message: str):
    """
    Send WhatsApp message via Twilio.

    @param to: WhatsApp number (format: whatsapp:+1234567890)
    @param message: Message text to send
    """
    try:
        client = get_twilio_client()
        from_number = os.getenv('TWILIO_WHATSAPP_NUMBER')

        message_obj = client.messages.create(
            body=message,
            from_=from_number,
            to=to
        )

        logger.info(f"📤 Sent WhatsApp message to {to}: {message_obj.sid}")

    except Exception as e:
        logger.error(f"Failed to send WhatsApp message: {e}")


@router.post("/webhook/whatsapp")
async def whatsapp_webhook(
    From: str = Form(...),
    MediaUrl0: Optional[str] = Form(None),
    NumMedia: int = Form(0),
    Body: Optional[str] = Form(None),
    pipeline: PosterIngestionPipeline = Depends(get_ingestion_pipeline)
):
    """
    Twilio WhatsApp webhook endpoint.

    Receives incoming WhatsApp messages, processes image attachments,
    and sends confirmation responses.
    """
    logger.info(f"📱 WhatsApp message from {From}")

    # Check if message has media
    if NumMedia == 0 or not MediaUrl0:
        await send_whatsapp_message(
            From,
            "👋 Hi! Send me an event poster image and I'll process it for you."
        )
        return {"status": "no_media"}

    # Download image from Twilio
    try:
        # Twilio URLs require authentication
        account_sid = os.getenv('TWILIO_ACCOUNT_SID')
        auth_token = os.getenv('TWILIO_AUTH_TOKEN')

        image_path = await download_image(MediaUrl0, auth=(account_sid, auth_token))

        # Run ingestion pipeline
        logger.info(f"🔄 Processing poster from {From}...")
        result = await pipeline.ingest(image_path)

        # Send response to user
        if result.accepted:
            response_msg = (
                f"✅ Event poster accepted!\n\n"
                f"Processing for enrichment... You'll see it on the website soon.\n"
                f"Processing time: {result.processing_time:.1f}s"
            )
        else:
            response_msg = f"❌ Poster rejected\n\nReason: {result.rejection_reason}"

        await send_whatsapp_message(From, response_msg)

        # Cleanup temp file
        if os.path.exists(image_path):
            os.remove(image_path)

        return {
            "status": "processed",
            "accepted": result.accepted,
            "reason": result.rejection_reason
        }

    except Exception as e:
        logger.error(f"❌ WhatsApp processing failed: {e}")
        await send_whatsapp_message(
            From,
            f"❌ Error processing your image. Please try again or contact support."
        )
        raise HTTPException(status_code=500, detail=str(e))
```

**What to copy:** This entire file

### Step 3A.4: Add WhatsApp Routes to Main App (5 min)

**File:** `apps/ingestion_api/main.py`

**Add import:**

```python
from apps.ingestion_api import whatsapp
```

**Add router:**

```python
# After existing router
app.include_router(whatsapp.router, prefix="/api/v1")
```

### Step 3A.5: Configure Twilio Webhook (5 min)

**In Twilio Console:**

1. Go to Messaging → Settings → WhatsApp sandbox settings
2. Set "When a message comes in" to:
   ```
   https://your-service.up.railway.app/api/v1/webhook/whatsapp
   ```
3. Method: HTTP POST
4. Save

**Test webhook:**

1. Send image to your Twilio WhatsApp number
2. Check Railway logs: `railway logs --follow`
3. Should see processing logs
4. Receive confirmation message in WhatsApp

---

## Part B: Telegram Integration (2-3 hours)

### Step 3B.1: Create Telegram Bot (10 min)

**Chat with BotFather:**

1. Open Telegram
2. Search for `@BotFather`
3. Send `/newbot`
4. Name: `Local Pulse Utrecht`
5. Username: `localpulse_utrecht_bot` (must end in \_bot)
6. Get API token: `1234567890:ABCdefGHIjklMNOpqrsTUVwxyz`

**Add to Railway:**

```bash
railway variables set TELEGRAM_BOT_TOKEN="your_token_here"
```

### Step 3B.2: Add Telegram Dependencies (2 min)

```bash
poetry add python-telegram-bot
```

### Step 3B.3: Create Telegram Bot Handler (45 min)

**File:** `apps/ingestion_api/telegram_bot.py`

**Code:**

```python
"""
Telegram Bot Handler

Purpose:
    Telegram bot that receives poster images and forwards to ingestion pipeline.
"""

import logging
import os
from pathlib import Path

from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from de_onderbuik.core.database import get_database_pool
from de_onderbuik.ingest_poster import PosterIngestionPipeline

logger = logging.getLogger(__name__)


class TelegramPosterBot:
    """Telegram bot for poster submissions."""

    def __init__(self, token: str, db_pool):
        self.token = token
        self.db_pool = db_pool
        self.pipeline = PosterIngestionPipeline(db_pool)
        self.application = None

    async def start_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /start command."""
        await update.message.reply_text(
            "👋 Welcome to Local Pulse Utrecht!\n\n"
            "Send me an event poster image and I'll process it.\n\n"
            "Supported: Concerts, theater, festivals, DJ nights, cultural events"
        )

    async def help_command(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /help command."""
        await update.message.reply_text(
            "📸 How to use:\n\n"
            "1. Take a photo of an event poster\n"
            "2. Send it to me\n"
            "3. I'll detect, classify, and process it\n\n"
            "✅ Accepted: Event posters with dates\n"
            "❌ Rejected: Ads, menus, duplicates"
        )

    async def handle_photo(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle photo messages."""
        logger.info(f"📸 Photo received from {update.effective_user.username}")

        # Send processing message
        processing_msg = await update.message.reply_text("⏳ Processing your poster...")

        try:
            # Download photo (get highest resolution)
            photo = update.message.photo[-1]
            photo_file = await photo.get_file()

            # Download to temp path
            temp_path = f"/tmp/telegram_{photo.file_id}.jpg"
            await photo_file.download_to_drive(temp_path)

            logger.info(f"📥 Downloaded photo: {temp_path}")

            # Run ingestion pipeline
            result = await self.pipeline.ingest(temp_path)

            # Send result to user
            if result.accepted:
                await processing_msg.edit_text(
                    f"✅ Event poster accepted!\n\n"
                    f"Your poster is being processed and will appear on the website soon.\n\n"
                    f"Processing time: {result.processing_time:.1f}s\n"
                    f"Confidence: {result.classification_confidence:.0%}"
                )
            else:
                await processing_msg.edit_text(
                    f"❌ Poster rejected\n\n"
                    f"Reason: {result.rejection_reason}\n\n"
                    f"Please try a different image or check if this is an event poster."
                )

            # Cleanup
            if os.path.exists(temp_path):
                os.remove(temp_path)

        except Exception as e:
            logger.error(f"❌ Telegram processing failed: {e}")
            await processing_msg.edit_text(
                f"❌ Error processing your image.\n\n"
                f"Please try again or contact support."
            )

    async def handle_document(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle document/file messages (in case users send files instead of photos)."""
        # Check if it's an image document
        document = update.message.document

        if document.mime_type and document.mime_type.startswith('image/'):
            # Process like a photo
            await update.message.reply_text("⏳ Processing your image file...")

            # Download and process similar to handle_photo
            file = await document.get_file()
            temp_path = f"/tmp/telegram_{document.file_id}{Path(document.file_name).suffix}"
            await file.download_to_drive(temp_path)

            result = await self.pipeline.ingest(temp_path)

            # Send response (same logic as handle_photo)
            if result.accepted:
                await update.message.reply_text(
                    f"✅ Event poster accepted! Processing time: {result.processing_time:.1f}s"
                )
            else:
                await update.message.reply_text(
                    f"❌ Rejected: {result.rejection_reason}"
                )

            if os.path.exists(temp_path):
                os.remove(temp_path)
        else:
            await update.message.reply_text(
                "❌ Please send an image file (JPEG, PNG)"
            )

    def setup(self):
        """Set up bot handlers."""
        self.application = Application.builder().token(self.token).build()

        # Command handlers
        self.application.add_handler(CommandHandler("start", self.start_command))
        self.application.add_handler(CommandHandler("help", self.help_command))

        # Message handlers
        self.application.add_handler(
            MessageHandler(filters.PHOTO, self.handle_photo)
        )
        self.application.add_handler(
            MessageHandler(filters.Document.IMAGE, self.handle_document)
        )

        logger.info("✅ Telegram bot handlers configured")

    async def start(self):
        """Start the bot (run in background)."""
        await self.application.initialize()
        await self.application.start()
        await self.application.updater.start_polling()
        logger.info("🤖 Telegram bot started and polling...")

    async def stop(self):
        """Stop the bot."""
        if self.application:
            await self.application.updater.stop()
            await self.application.stop()
            await self.application.shutdown()
            logger.info("🛑 Telegram bot stopped")


# Global bot instance
_telegram_bot: Optional[TelegramPosterBot] = None


async def init_telegram_bot(db_pool):
    """Initialize Telegram bot (call on startup)."""
    global _telegram_bot

    token = os.getenv('TELEGRAM_BOT_TOKEN')
    if not token:
        logger.warning("⚠️  TELEGRAM_BOT_TOKEN not set, Telegram integration disabled")
        return

    _telegram_bot = TelegramPosterBot(token, db_pool)
    _telegram_bot.setup()
    await _telegram_bot.start()
    logger.info("✅ Telegram bot initialized")


async def shutdown_telegram_bot():
    """Shutdown Telegram bot (call on shutdown)."""
    if _telegram_bot:
        await _telegram_bot.stop()
```

**What to copy:** This entire file

### Step 3A.4: Update Main App with WhatsApp + Telegram (10 min)

**File:** `apps/ingestion_api/main.py`

**Add imports:**

```python
from apps.ingestion_api import whatsapp, telegram_bot
```

**Update startup event:**

```python
@app.on_event("startup")
async def startup():
    """Initialize services on startup."""
    await init_app_state()

    # Initialize Telegram bot
    from apps.ingestion_api.dependencies import _db_pool
    await telegram_bot.init_telegram_bot(_db_pool)

@app.on_event("shutdown")
async def shutdown():
    """Cleanup on shutdown."""
    await telegram_bot.shutdown_telegram_bot()
    await shutdown_app_state()
```

**Add WhatsApp router:**

```python
# Include WhatsApp routes
app.include_router(whatsapp.router, prefix="/api/v1")
```

### Step 3A.5: Deploy Updated Service (5 min)

**Commit and deploy:**

```bash
git add .
git commit -m "Add WhatsApp and Telegram integration"
railway up
```

**Verify deployment:**

```bash
railway logs --follow
# Should see: "✅ Telegram bot initialized and polling..."
```

### Step 3A.6: Test WhatsApp Integration (10 min)

**Test flow:**

1. Open WhatsApp
2. Send image to your Twilio sandbox number
3. Check Railway logs for processing
4. Should receive confirmation message

**Expected log output:**

```
📱 WhatsApp message from whatsapp:+1234567890
📥 Downloaded image: /tmp/...
📸 Ingesting poster: /tmp/...
📐 Step 1: Detecting and cropping...
✅ Poster detected and cropped
🔮 Step 2: Classifying...
✅ Classification: EVENT
✅ Poster accepted
📤 Sent WhatsApp message: ...
```

### Step 3B.7: Test Telegram Integration (10 min)

**Test flow:**

1. Open Telegram
2. Search for your bot: `@localpulse_utrecht_bot`
3. Send `/start` - should get welcome message
4. Send poster image
5. Should receive processing status and confirmation

**Expected messages:**

```
You: /start
Bot: 👋 Welcome to Local Pulse Utrecht!...

You: [sends poster image]
Bot: ⏳ Processing your poster...
     (updates to)
     ✅ Event poster accepted!
     Processing time: 8.3s
     Confidence: 100%
```

---

## Testing Checklist

WhatsApp Integration:

- [ ] ✅ Twilio webhook receives messages
- [ ] ✅ Images download successfully
- [ ] ✅ Ingestion pipeline processes images
- [ ] ✅ Confirmation messages sent back
- [ ] ✅ Rejection messages sent for non-events
- [ ] ✅ Error handling works (corrupted images, etc.)

Telegram Integration:

- [ ] ✅ Bot responds to `/start` and `/help`
- [ ] ✅ Photos are processed correctly
- [ ] ✅ Document/file images work
- [ ] ✅ Status messages update correctly
- [ ] ✅ Error cases handled gracefully

---

## Troubleshooting

**WhatsApp: No messages received**

```bash
# Check webhook URL in Twilio console
# Verify it matches your Railway deployment URL
echo "https://$(railway domain)/api/v1/webhook/whatsapp"

# Test webhook manually
curl -X POST https://your-service.up.railway.app/api/v1/webhook/whatsapp \
  -d "From=whatsapp:+1234567890" \
  -d "NumMedia=0"
```

**Telegram: Bot not responding**

```bash
# Check bot token is valid
railway variables get TELEGRAM_BOT_TOKEN

# Check logs for bot startup
railway logs | grep "Telegram bot"
# Should see: "✅ Telegram bot initialized"
```

**Images not downloading:**

```bash
# Check Twilio auth credentials
railway variables get TWILIO_ACCOUNT_SID
railway variables get TWILIO_AUTH_TOKEN

# Test download manually in Railway shell
railway run python -c "import requests; ..."
```

---

## Success Criteria

Phase 3 is complete when:

✅ WhatsApp webhook configured and receiving messages  
✅ Telegram bot running and responding to commands  
✅ Users can submit posters via both platforms  
✅ Confirmation messages sent correctly  
✅ Rejected posters get appropriate error messages  
✅ End-to-end test: Send poster → Receive confirmation → Check database  
✅ Multiple concurrent users can submit (test with 3-5 people)

**Time Spent:** Should be 5-7 hours total (3-4 WhatsApp + 2-3 Telegram)

**Next Step:** Phase 4 - Enrichment Worker (automatic background processing)

---

## Deliverable

Working messaging integrations:

- WhatsApp bot at: Your Twilio sandbox number
- Telegram bot at: `@localpulse_utrecht_bot`
- Both forwarding to ingestion API
- Users receiving real-time feedback
- Posters being stored in Railway Volume
- Ready for automatic enrichment (Phase 4)

**Reference:** See [PRODUCTION_ARCHITECTURE.md](../PRODUCTION_ARCHITECTURE.md) for full context on how messaging fits into overall architecture.
