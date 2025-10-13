# Telegram Bot Setup for Poster Ingestion

Quick guide to set up a Telegram bot as an alternative to WhatsApp (while waiting for WhatsApp Business verification).

## Why Telegram?

✅ **No verification needed** - Start immediately  
✅ **Easy bot creation** - Just talk to @BotFather  
✅ **Same message handling pattern** - Easy to swap to WhatsApp later  
✅ **Free and scalable** - No API limits for personal use

---

## Setup Steps

### 1. Create a Telegram Bot

1. Open Telegram and search for [@BotFather](https://t.me/botfather)
2. Send `/newbot` command
3. Choose a name (e.g., "LocalPulse Poster Bot")
4. Choose a username (must end in 'bot', e.g., `localpulse_poster_bot`)
5. Copy the bot token (looks like: `123456789:ABCdefGHIjklMNOpqrsTUVwxyz`)

### 2. Set Environment Variables

Add to your `.env` file or export:

```bash
export TELEGRAM_BOT_TOKEN="your_bot_token_from_botfather"
export MOONDREAM_API_KEY="your_moondream_key"
export DATABASE_URL="postgresql://user:pass@host:port/dbname"
```

### 3. Install Dependencies

```bash
poetry install
```

### 4. Run the Bot

**Option A: Standalone bot** (recommended for testing)

```bash
python -m apps.ingestion.run_telegram_bot
```

**Option B: Alongside FastAPI** (for production)

```python
# In your main FastAPI app
from apps.ingestion.api.telegram_bot import TelegramBotService
import asyncio

bot_service = TelegramBotService(pipeline, bot_token)
asyncio.create_task(bot_service.start())
```

---

## Usage

### User Workflow

1. User finds your bot on Telegram (search by username)
2. User sends `/start` to begin
3. User takes a photo of an event poster
4. User sends the photo to the bot
5. Bot processes (~8 seconds):
   - ✅ Detects and crops poster
   - ✅ Classifies as event/non-event
   - ✅ Checks for duplicates
6. Bot sends feedback: **Accepted** ✅ or **Rejected** ❌ with reason

### Bot Commands

- `/start` - Welcome message and instructions
- `/help` - Usage guide
- `/stats` - View ingestion statistics

---

## Architecture

```
Telegram User
    │
    │ Photo Message
    ▼
TelegramBotService
    │
    │ Downloads to /tmp
    ▼
PosterIngestionPipeline
    │
    ├──▶ Moondream: Detect & Crop
    ├──▶ Moondream: Event Classification
    ├──▶ SSCD: Duplicate Detection
    └──▶ PostgreSQL: Store accepted posters
```

---

## Migration to WhatsApp (Later)

When WhatsApp Business verification completes, you can easily swap:

**Current (Telegram):**

```python
async def handle_photo(update: Update, context):
    photo = update.message.photo[-1]
    await photo.download_to_drive(temp_path)
    result = await pipeline.ingest(temp_path)
    await send_feedback(update, result)
```

**Future (WhatsApp via Twilio):**

```python
@app.route("/whatsapp", methods=['POST'])
async def whatsapp_webhook():
    media_url = request.values.get('MediaUrl0')
    # Download image from media_url
    result = await pipeline.ingest(temp_path)
    # Send WhatsApp reply via Twilio
```

**Same pipeline, different input source!** 🎯

---

## Testing

Send test photos to your bot:

1. **Valid event poster** → Should be accepted
2. **Advertisement/menu** → Should be rejected (not an event)
3. **Same poster twice** → Second should be rejected (duplicate)
4. **Random landscape photo** → Should be rejected (no poster detected)

---

## Troubleshooting

### Bot not responding

- Check bot token is correct
- Ensure bot is running (`python -m apps.ingestion.run_telegram_bot`)
- Check logs for errors

### "No poster detected"

- Photo must show a clear poster
- Better lighting helps
- Get closer to the poster

### Database connection errors

- Verify `DATABASE_URL` is correct
- Check database is running
- Ensure migrations are applied

---

## Production Deployment

For production, consider:

1. **Use webhooks** instead of polling (more efficient)
2. **Run as systemd service** or in Docker
3. **Set up proper logging** (structured logs)
4. **Monitor stats** endpoint
5. **Rate limiting** for spam protection

Example webhook setup:

```python
await application.run_webhook(
    listen="0.0.0.0",
    port=8443,
    url_path="telegram-webhook",
    webhook_url=f"https://yourdomain.com/telegram-webhook"
)
```

---

## Next Steps

- [ ] Create bot with @BotFather
- [ ] Set environment variables
- [ ] Run bot: `python -m apps.ingestion.run_telegram_bot`
- [ ] Test with a few photos
- [ ] Share bot username with friends
- [ ] Monitor ingestion stats with `/stats`

---

**Questions?** Check the logs in your terminal - they're very detailed!
