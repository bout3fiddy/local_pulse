# Quick Start Guide

Get up and running with Local Pulse in just 5 minutes! This guide will help you analyze your first event poster.

## What is Local Pulse?

Local Pulse is an AI-powered system that automatically extracts event information from poster images. Simply send it a poster, and it returns structured data about the event including:

- 🎵 Event name and artists
- 📍 Venue and location
- 📅 Date and time
- 💰 Ticket prices
- 📞 Contact information

## Choose Your Interface

### Option 1: WhatsApp Bot (Easiest)

**Perfect for:** Quick poster analysis on your phone

1. **Join the WhatsApp sandbox** (one-time setup):

   - Send `join neighbor-brave` to `+1 415 523 8886`
   - You'll receive a confirmation message

2. **Send your poster**:

   - Take a photo of any event poster
   - Send it to the WhatsApp bot
   - Wait 10-30 seconds for analysis

3. **Get results**:
   - Receive structured event information
   - Ask questions like "What electronic music events are happening this weekend?"

**Example conversation:**

```
You: [Send poster image]
Bot: Thanks for the poster! 🎉 I'm analyzing it now...

Bot: ✅ Found an amazing event!

🎵 Electronic Music Festival 2025
📍 Amsterdam Dance Event, Museumplein 10
📅 July 15-17, 2025
🕐 7:00 PM - 2:00 AM
💰 €45-85 / Day Pass €25

Featuring: DJ Shadow, Bonobo, Thievery Corporation

The event has been saved to your database! 🎯
```

### Option 2: Python API (Most Flexible)

**Perfect for:** Developers and batch processing

1. **Install Local Pulse**:

   ```bash
   pip install local-pulse
   # or
   git clone <repository-url>
   cd local_pulse
   poetry install
   ```

2. **Set up API keys**:

   ```bash
   export OPENROUTER_API_KEY="your-openrouter-key"
   export REPLICATE_API_KEY="your-replicate-key"
   ```

3. **Analyze your first poster**:

   ```python
   import asyncio
   import local_pulse

   async def analyze_poster():
       result = await local_pulse.analyze_poster("path/to/poster.jpg")

       if result["success"]:
           for event in result["events"]:
               print(f"🎵 {event['eventName']}")
               print(f"📍 {event['venue']['name']}")
               print(f"📅 {event['date']['rawText']}")
       else:
           print(f"❌ Error: {result['error']}")

   # Run the analysis
   asyncio.run(analyze_poster())
   ```

### Option 3: Command Line (Best for Batch Processing)

**Perfect for:** Processing multiple posters at once

1. **Process a single poster**:

   ```bash
   python e2e_pipeline.py "./images/poster.jpg"
   ```

2. **Process a whole directory**:

   ```bash
   python e2e_pipeline.py "./images/"
   ```

3. **Results are saved to**:
   - Individual events: `parsed_events/poster_name.json`
   - Batch summary: `batch_results.json`

## 5-Minute Test Drive

Want to test Local Pulse right now? Here's the fastest way:

### Using WhatsApp (No Setup Required)

1. **Join sandbox**: Text `join neighbor-brave` to `+1 415 523 8886`
2. **Send test poster**: Use any event poster image from your phone
3. **Get results**: Receive structured event data in seconds

### Using Python (2-Minute Setup)

1. **Get API keys** (free tier available):

   - OpenRouter: [openrouter.ai](https://openrouter.ai) → Get $1 free credit
   - Replicate: [replicate.com](https://replicate.com) → Get $5 free credit

2. **Quick test**:

   ```bash
   # Set API keys
   export OPENROUTER_API_KEY="sk-or-v1-your-key"
   export REPLICATE_API_KEY="r8_your-key"

   # Clone and test
   git clone <repository-url>
   cd local_pulse
   poetry install
   poetry run python e2e_pipeline.py example/example_image.JPG
   ```

3. **Check results**:
   ```bash
   cat parsed_events/example_image.json
   ```

## Example Results

Here's what Local Pulse extracts from a typical event poster:

```json
{
  "eventName": "Summer Music Festival",
  "artists": ["The Headliners", "Supporting Act", "DJ Set"],
  "venue": {
    "name": "Central Park",
    "address": "New York, NY",
    "locationDetails": "Great Lawn"
  },
  "date": {
    "rawText": "August 15-17, 2025",
    "startDate_iso_8601": "2025-08-15",
    "endDate_iso_8601": "2025-08-17"
  },
  "time": {
    "rawText": "Gates open 6 PM",
    "startTime_24h": "18:00"
  },
  "price": {
    "rawText": "$75 GA / $150 VIP",
    "priceRange": [75.0, 150.0],
    "currency": "USD",
    "isFree": false
  },
  "extractionConfidence": 0.89
}
```

## What's Next?

Now that you've seen Local Pulse in action, explore more features:

### For WhatsApp Users

- **Ask conversational questions**: "What free events are happening this weekend?"
- **Search by venue**: "Events at Madison Square Garden"
- **Filter by genre**: "Electronic music events in Amsterdam"

### For Developers

- **Batch processing**: Process hundreds of posters automatically
- **Custom configuration**: Fine-tune detection and analysis settings
- **Integration**: Build Local Pulse into your own applications

### For Everyone

- **Event database**: All analyzed events are automatically saved
- **Search functionality**: Find events by date, venue, artist, or price
- **Export options**: Get data in JSON, CSV, or other formats

## Getting Help

### Common Issues

**"No API key found"**

- Set environment variables: `OPENROUTER_API_KEY` and `REPLICATE_API_KEY`
- Or pass keys directly in Python: `analyze_poster("image.jpg", openrouter_api_key="...")`

**"WhatsApp not responding"**

- Make sure you joined the sandbox with the exact message: `join neighbor-brave`
- Send to the correct number: `+1 415 523 8886`

**"Poor extraction quality"**

- Try a clearer image with better lighting
- Ensure text is readable in the original poster
- Use higher confidence settings for better accuracy

### Need More Help?

- 📖 **Full Documentation**: [docs/README.md](../README.md)
- 🚀 **Installation Guide**: [getting-started/installation.md](./installation.md)
- 🔧 **Configuration**: [technical/configuration.md](../technical/configuration.md)
- 🐛 **Troubleshooting**: [troubleshooting/common-issues.md](../troubleshooting/common-issues.md)

## Success! 🎉

You've successfully analyzed your first event poster with Local Pulse! The system is now ready to help you:

- **Digitize event information** from any poster
- **Build event databases** automatically
- **Search and filter events** with natural language
- **Integrate AI-powered analysis** into your workflows

Ready to dive deeper? Check out our [User Guides](../user-guides/) for advanced features and use cases.

---

**Time to complete**: 5 minutes  
**Prerequisites**: None (WhatsApp) or API keys (Python)  
**Next steps**: [Installation Guide](./installation.md) or [WhatsApp Bot Guide](../user-guides/whatsapp-bot.md)
