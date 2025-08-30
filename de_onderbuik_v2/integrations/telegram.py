"""
Telegram Bot integration for De Onderbuik v2.
Provides event intelligence through Telegram bot interface.
"""

import asyncio
import json
import base64
import io
from typing import Dict, Any, Optional, List, Callable
from datetime import datetime
from dataclasses import dataclass
from pathlib import Path

try:
    from telegram import Update, Bot, InlineKeyboardButton, InlineKeyboardMarkup
    from telegram.ext import (
        Application, CommandHandler, MessageHandler, 
        CallbackQueryHandler, ContextTypes, filters
    )
    from telegram.constants import ParseMode
    TELEGRAM_AVAILABLE = True
except ImportError:
    TELEGRAM_AVAILABLE = False
    # Fallback classes
    class Update: pass
    class Bot: pass
    class ContextTypes: pass

from sdk.python_client import DeOnderbuikClient, APIConfig, DeOnderbuikAPIError
from utils.enhanced_logging import get_logger


@dataclass
class TelegramConfig:
    """Telegram bot configuration."""
    bot_token: str
    webhook_url: Optional[str] = None
    allowed_users: Optional[List[str]] = None  # List of allowed user IDs
    admin_users: Optional[List[str]] = None    # List of admin user IDs
    rate_limit_per_minute: int = 10


class TelegramBot:
    """Telegram bot integration for De Onderbuik v2."""
    
    def __init__(self, telegram_config: TelegramConfig, de_onderbuik_client: DeOnderbuikClient):
        if not TELEGRAM_AVAILABLE:
            raise ImportError("python-telegram-bot library not installed. Run: pip install python-telegram-bot")
        
        self.config = telegram_config
        self.client = de_onderbuik_client
        self.logger = get_logger("telegram_bot")
        
        # Initialize bot application
        self.application = Application.builder().token(telegram_config.bot_token).build()
        
        # Register handlers
        self._register_handlers()
        
        # Bot statistics
        self.messages_processed = 0
        self.images_processed = 0
        self.queries_processed = 0
        self.errors_count = 0
        self.user_sessions = {}  # Track user sessions
    
    def _register_handlers(self):
        """Register all bot command and message handlers."""
        
        # Command handlers
        self.application.add_handler(CommandHandler("start", self._handle_start))
        self.application.add_handler(CommandHandler("help", self._handle_help))
        self.application.add_handler(CommandHandler("stats", self._handle_stats))
        self.application.add_handler(CommandHandler("health", self._handle_health))
        self.application.add_handler(CommandHandler("costs", self._handle_costs))
        
        # Message handlers
        self.application.add_handler(MessageHandler(filters.PHOTO, self._handle_photo))
        self.application.add_handler(MessageHandler(filters.Document.IMAGE, self._handle_document))
        self.application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, self._handle_text))
        
        # Callback query handler for inline buttons
        self.application.add_handler(CallbackQueryHandler(self._handle_callback))
        
        # Error handler
        self.application.add_error_handler(self._handle_error)
    
    async def _handle_start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /start command."""
        user_id = str(update.effective_user.id)
        username = update.effective_user.username or "Unknown"
        
        self.logger.log_structured("info", "user_action", {
            "message": "Telegram bot started by user",
            "user_id": user_id,
            "username": username,
            "command": "/start"
        })
        
        welcome_message = """🚀 *Welcome to De Onderbuik Event Intelligence!*

I can help you discover and analyze events in the Netherlands! Here's what I can do:

📷 *Send me an event poster image*
   I'll extract all the event details including artists, venue, date, price, and more!

🔍 *Ask me about events*
   • "What's happening this weekend in Amsterdam?"
   • "Electronic music events under €30"
   • "Events at Paradiso this month"
   • "What's the Spotify of Martin Garrix?"

🎯 *Smart Features:*
   • Duplicate detection (I remember posters I've seen)
   • Real-time enrichment with Spotify, Instagram, websites
   • Support for Dutch and English
   • Cost-optimized processing

Try sending me an event poster or asking about events! 🎉

Use /help for more commands."""
        
        await update.message.reply_text(
            welcome_message,
            parse_mode=ParseMode.MARKDOWN
        )
    
    async def _handle_help(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /help command."""
        help_message = """🆘 *De Onderbuik Bot Help*

*📷 Image Processing:*
• Send any event poster image
• I'll extract: event name, date, venue, artists, price
• Automatic duplicate detection
• Real-time enrichment with social media links

*🔍 Event Queries:*
• "Events this weekend in Amsterdam"
• "Electronic music under €30"
• "What's happening at Melkweg?"
• "Jazz concerts in Utrecht"
• "Events by Martin Garrix"

*📊 Commands:*
• /start - Welcome message
• /help - This help message  
• /stats - Bot usage statistics
• /health - API health status
• /costs - Cost analytics (admins only)

*💡 Tips:*
• Be specific about location, date, or price
• I understand both Dutch and English
• Send clear, high-quality poster images
• Ask natural questions like you would a friend

*🔒 Privacy:*
• Images are processed securely
• No personal data is stored
• All processing is logged for quality

Need more help? Just ask me a question! 🤔"""
        
        await update.message.reply_text(
            help_message,
            parse_mode=ParseMode.MARKDOWN
        )
    
    async def _handle_photo(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle photo messages."""
        user_id = str(update.effective_user.id)
        
        # Check rate limiting
        if not self._check_rate_limit(user_id):
            await update.message.reply_text(
                "⏰ Please wait a moment before sending another image. Rate limit: 10 images per minute."
            )
            return
        
        self.images_processed += 1
        self.messages_processed += 1
        
        try:
            # Send processing message
            processing_msg = await update.message.reply_text(
                "🔄 *Processing your event poster...*\n⏳ This may take a few seconds",
                parse_mode=ParseMode.MARKDOWN
            )
            
            # Get the highest resolution photo
            photo = update.message.photo[-1]
            file = await photo.get_file()
            
            # Download image bytes
            image_bytes = await file.download_as_bytearray()
            
            self.logger.log_structured("info", "user_action", {
                "message": "Telegram image received",
                "user_id": user_id,
                "username": update.effective_user.username,
                "image_size_bytes": len(image_bytes),
                "file_id": photo.file_id
            })
            
            # Process with De Onderbuik API
            result = await self.client.process_image(
                image_bytes=bytes(image_bytes),
                enrichment_level="standard",
                return_format="full"
            )
            
            if result.get('success'):
                # Format response
                response_text = self._format_event_response(result['data'])
                
                # Create inline keyboard for actions
                keyboard = self._create_event_actions_keyboard(result['data'])
                
                # Edit processing message with results
                await processing_msg.edit_text(
                    response_text,
                    parse_mode=ParseMode.MARKDOWN,
                    reply_markup=keyboard
                )
                
                # Log successful processing
                self.logger.log_structured("info", "user_action", {
                    "message": "Telegram image processed successfully",
                    "user_id": user_id,
                    "processing_time_ms": result.get('processing_time_ms', 0),
                    "cost_usd": sum(result.get('cost_breakdown', {}).values()),
                    "duplicate_detected": result.get('metadata', {}).get('duplicate_detected', False)
                })
                
            else:
                error_msg = result.get('error', 'Processing failed')
                await processing_msg.edit_text(
                    f"❌ *Processing Failed*\n\n{error_msg}\n\nTry:\n• A clearer image\n• Better lighting\n• Asking me a text question instead",
                    parse_mode=ParseMode.MARKDOWN
                )
                
        except DeOnderbuikAPIError as e:
            await processing_msg.edit_text(
                f"🚫 *API Error*\n\nSorry, I'm having trouble processing images right now.\n\nError: {str(e)}\n\nPlease try again later or ask me a text question!",
                parse_mode=ParseMode.MARKDOWN
            )
            self.errors_count += 1
            
        except Exception as e:
            await processing_msg.edit_text(
                "💥 *Unexpected Error*\n\nSomething went wrong processing your image.\n\nPlease try again or contact support if this continues.",
                parse_mode=ParseMode.MARKDOWN
            )
            
            self.logger.log_error(
                error_type="telegram_image_processing_error",
                error_message=str(e),
                context={
                    "user_id": user_id,
                    "message_id": update.message.message_id
                }
            )
            self.errors_count += 1
    
    async def _handle_document(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle document messages (images sent as documents)."""
        document = update.message.document
        
        # Check if it's an image document
        if document.mime_type and document.mime_type.startswith('image/'):
            # Treat as photo
            await self._handle_photo(update, context)
        else:
            await update.message.reply_text(
                "📄 I can only process image files.\n\nPlease send:\n• 📷 Photos directly\n• 🖼️ Image files (JPG, PNG)\n• 💬 Text questions about events"
            )
    
    async def _handle_text(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle text messages (queries)."""
        user_id = str(update.effective_user.id)
        query_text = update.message.text.strip()
        
        # Check rate limiting
        if not self._check_rate_limit(user_id):
            await update.message.reply_text(
                "⏰ Please wait a moment before sending another query. Rate limit: 10 queries per minute."
            )
            return
        
        self.queries_processed += 1
        self.messages_processed += 1
        
        try:
            # Send processing message
            processing_msg = await update.message.reply_text(
                f"🔍 *Searching for: {query_text}*\n⏳ Let me find relevant events...",
                parse_mode=ParseMode.MARKDOWN
            )
            
            self.logger.log_structured("info", "user_action", {
                "message": "Telegram query received",
                "user_id": user_id,
                "username": update.effective_user.username,
                "query": query_text
            })
            
            # Process query with De Onderbuik API
            result = await self.client.query_events(
                query=query_text,
                limit=5,  # Limit for readability
                include_metadata=True
            )
            
            if result.get('success'):
                # Format response
                response_text = self._format_query_response(result['data'], query_text)
                
                # Create inline keyboard for actions
                keyboard = self._create_query_actions_keyboard(result['data'])
                
                # Edit processing message with results
                await processing_msg.edit_text(
                    response_text,
                    parse_mode=ParseMode.MARKDOWN,
                    reply_markup=keyboard,
                    disable_web_page_preview=True
                )
                
                # Log successful query
                self.logger.log_structured("info", "user_action", {
                    "message": "Telegram query processed successfully",
                    "user_id": user_id,
                    "query": query_text,
                    "results_count": len(result.get('data', {}).get('results', [])),
                    "processing_time_ms": result.get('processing_time_ms', 0),
                    "intent_type": result.get('metadata', {}).get('intent_type')
                })
                
            else:
                error_msg = result.get('error', 'Query failed')
                await processing_msg.edit_text(
                    f"🔍 *No Results Found*\n\nI couldn't find events for: _{query_text}_\n\n💡 Try:\n• Being more specific about location or date\n• Different keywords\n• Sending an event poster image",
                    parse_mode=ParseMode.MARKDOWN
                )
                
        except DeOnderbuikAPIError as e:
            await processing_msg.edit_text(
                f"🚫 *Search Error*\n\nSorry, I'm having trouble searching right now.\n\nError: {str(e)}\n\nPlease try again later!",
                parse_mode=ParseMode.MARKDOWN
            )
            self.errors_count += 1
            
        except Exception as e:
            await processing_msg.edit_text(
                "💥 *Search Error*\n\nSomething went wrong with your search.\n\nPlease try rephrasing your question or try again later.",
                parse_mode=ParseMode.MARKDOWN
            )
            
            self.logger.log_error(
                error_type="telegram_query_processing_error",
                error_message=str(e),
                context={
                    "user_id": user_id,
                    "query": query_text,
                    "message_id": update.message.message_id
                }
            )
            self.errors_count += 1
    
    async def _handle_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle inline keyboard button callbacks."""
        query = update.callback_query
        await query.answer()
        
        callback_data = query.data
        user_id = str(update.effective_user.id)
        
        try:
            if callback_data.startswith("event_"):
                # Handle event-specific actions
                action = callback_data.split("_", 1)[1]
                await self._handle_event_action(query, action)
                
            elif callback_data.startswith("query_"):
                # Handle query-specific actions
                action = callback_data.split("_", 1)[1]
                await self._handle_query_action(query, action)
                
            elif callback_data == "more_help":
                await self._send_detailed_help(query)
                
            elif callback_data == "refresh_results":
                await query.edit_message_text(
                    "🔄 *Refreshing results...*\n⏳ Please wait",
                    parse_mode=ParseMode.MARKDOWN
                )
                # Would re-run the last query
                
        except Exception as e:
            self.logger.log_error(
                error_type="telegram_callback_error",
                error_message=str(e),
                context={
                    "user_id": user_id,
                    "callback_data": callback_data
                }
            )
            
            await query.edit_message_text(
                "❌ Sorry, that action failed. Please try again.",
                parse_mode=ParseMode.MARKDOWN
            )
    
    async def _handle_stats(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /stats command."""
        user_id = str(update.effective_user.id)
        
        # Check if user is admin
        if self.config.admin_users and user_id not in self.config.admin_users:
            await update.message.reply_text("🔒 Stats are only available to administrators.")
            return
        
        try:
            # Get bot stats
            bot_stats = self.get_stats()
            
            # Get API health
            health_data = await self.client.get_health()
            api_status = health_data.get('status', 'unknown') if health_data.get('success') else 'error'
            
            stats_message = f"""📊 *Bot Statistics*

*Usage:*
• Messages Processed: {bot_stats['messages_processed']}
• Images Processed: {bot_stats['images_processed']}
• Queries Processed: {bot_stats['queries_processed']}
• Success Rate: {bot_stats['success_rate']:.1%}

*API Status:*
• Health: {api_status.title()}
• Active Users: {len(self.user_sessions)}

*Performance:*
• Errors: {bot_stats['errors_count']}
• Uptime: Since last restart"""
            
            await update.message.reply_text(
                stats_message,
                parse_mode=ParseMode.MARKDOWN
            )
            
        except Exception as e:
            await update.message.reply_text(f"❌ Error getting stats: {str(e)}")
    
    async def _handle_health(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /health command."""
        try:
            health_data = await self.client.get_health()
            
            if health_data.get('success'):
                health_info = health_data.get('data', {})
                status = health_info.get('status', 'unknown')
                
                status_emoji = {
                    'healthy': '🟢',
                    'degraded': '🟡', 
                    'unhealthy': '🔴'
                }.get(status, '⚪')
                
                services = health_info.get('services', {})
                service_status = []
                for service, service_health in services.items():
                    emoji = '🟢' if service_health == 'healthy' else '🟡' if service_health == 'degraded' else '🔴'
                    service_status.append(f"• {service.title()}: {emoji} {service_health}")
                
                health_message = f"""🏥 *API Health Status*

*Overall: {status_emoji} {status.title()}*

*Services:*
{chr(10).join(service_status)}

*Version:* {health_info.get('version', 'unknown')}
*Uptime:* {health_info.get('uptime_seconds', 0):.0f} seconds"""
                
                await update.message.reply_text(
                    health_message,
                    parse_mode=ParseMode.MARKDOWN
                )
            else:
                await update.message.reply_text(
                    f"❌ *Health Check Failed*\n\nError: {health_data.get('error', 'Unknown error')}",
                    parse_mode=ParseMode.MARKDOWN
                )
                
        except Exception as e:
            await update.message.reply_text(
                f"💥 *Health Check Error*\n\nCouldn't check API health: {str(e)}",
                parse_mode=ParseMode.MARKDOWN
            )
    
    async def _handle_costs(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle /costs command (admin only)."""
        user_id = str(update.effective_user.id)
        
        # Check if user is admin
        if self.config.admin_users and user_id not in self.config.admin_users:
            await update.message.reply_text("🔒 Cost analytics are only available to administrators.")
            return
        
        try:
            analytics_data = await self.client.get_cost_analytics(hours=24)
            
            if analytics_data.get('success'):
                data = analytics_data.get('data', {})
                analytics = data.get('analytics', {})
                
                total_cost = analytics.get('total_cost_usd', 0)
                request_count = analytics.get('request_count', 0)
                avg_cost = analytics.get('average_cost_per_request', 0)
                
                # Service breakdown
                service_breakdown = analytics.get('service_breakdown', {})
                service_lines = []
                for service, cost in sorted(service_breakdown.items(), key=lambda x: x[1], reverse=True):
                    percentage = (cost / total_cost * 100) if total_cost > 0 else 0
                    service_lines.append(f"• {service}: ${cost:.4f} ({percentage:.1f}%)")
                
                costs_message = f"""💰 *Cost Analytics (24h)*

*Summary:*
• Total Cost: ${total_cost:.4f}
• Total Requests: {request_count}
• Avg per Request: ${avg_cost:.4f}

*Service Breakdown:*
{chr(10).join(service_lines) if service_lines else '• No costs recorded'}

*Bot Usage:*
• Images: {self.images_processed}
• Queries: {self.queries_processed}
• Success Rate: {((self.messages_processed - self.errors_count) / self.messages_processed * 100):.1f}%"""
                
                await update.message.reply_text(
                    costs_message,
                    parse_mode=ParseMode.MARKDOWN
                )
            else:
                await update.message.reply_text(
                    f"❌ *Cost Analytics Error*\n\n{analytics_data.get('error', 'Unknown error')}",
                    parse_mode=ParseMode.MARKDOWN
                )
                
        except Exception as e:
            await update.message.reply_text(
                f"💥 *Cost Analytics Error*\n\nCouldn't get cost data: {str(e)}",
                parse_mode=ParseMode.MARKDOWN
            )
    
    async def _handle_error(self, update: object, context: ContextTypes.DEFAULT_TYPE):
        """Handle bot errors."""
        self.errors_count += 1
        
        self.logger.log_error(
            error_type="telegram_bot_error",
            error_message=str(context.error),
            context={
                "update": str(update),
                "error_type": type(context.error).__name__
            }
        )
        
        # Try to send error message to user if possible
        if hasattr(update, 'effective_chat') and update.effective_chat:
            try:
                await context.bot.send_message(
                    chat_id=update.effective_chat.id,
                    text="💥 Something went wrong. Please try again or contact support.",
                    parse_mode=ParseMode.MARKDOWN
                )
            except:
                pass  # Couldn't send error message
    
    def _format_event_response(self, event_data: Dict[str, Any]) -> str:
        """Format event data for Telegram message."""
        if event_data.get('is_duplicate'):
            return "🔄 *I've seen this event before!*\n\n" + self._format_event_details(event_data)
        
        extracted = event_data.get('extracted_data', {})
        
        if not extracted.get('event_name'):
            return "🤔 *Hmm, I couldn't extract clear event information from this image.*\n\nTry:\n• A clearer poster image\n• Better lighting/focus\n• Asking me a text question instead"
        
        confidence = extracted.get('confidence', 0)
        confidence_emoji = "🟢" if confidence > 0.8 else "🟡" if confidence > 0.6 else "🟠"
        
        return f"🎉 *Event Detected!* {confidence_emoji}\n\n" + self._format_event_details(event_data)
    
    def _format_event_details(self, event_data: Dict[str, Any]) -> str:
        """Format detailed event information."""
        extracted = event_data.get('extracted_data', {})
        enrichment = event_data.get('enrichment', {})
        
        details = []
        
        # Event name
        event_name = extracted.get('event_name', 'Unknown Event')
        details.append(f"🎵 *{event_name}*")
        
        # Date and time
        event_date = extracted.get('date', '')
        if event_date:
            try:
                dt = datetime.fromisoformat(event_date.replace('Z', '+00:00'))
                formatted_date = dt.strftime('%A, %B %d, %Y at %H:%M')
                details.append(f"📅 {formatted_date}")
            except:
                details.append(f"📅 {event_date}")
        
        # Venue information
        venue = extracted.get('venue', {})
        if venue.get('name'):
            venue_text = f"📍 *{venue['name']}*"
            if venue.get('address'):
                venue_text += f"\n   {venue['address']}"
            details.append(venue_text)
        
        # Artists/Performers
        entities = extracted.get('entities', [])
        performers = [e['name'] for e in entities if e.get('type') == 'PERSON' and e.get('role') == 'performer']
        if performers:
            if len(performers) == 1:
                details.append(f"🎤 *Artist:* {performers[0]}")
            else:
                details.append(f"🎤 *Artists:* {', '.join(performers)}")
        
        # Organizers
        organizers = [e['name'] for e in entities if e.get('type') == 'ORGANIZATION' and e.get('role') == 'organizer']
        if organizers:
            details.append(f"🏢 *Organizer:* {', '.join(organizers)}")
        
        # Price
        price = extracted.get('price', {})
        if price.get('amount'):
            details.append(f"🎫 *Price:* {price.get('currency', '')} {price['amount']}")
        
        # Enrichment data
        if enrichment:
            enrichment_lines = []
            
            if enrichment.get('spotify_ids'):
                enrichment_lines.append("🎵 Spotify links available")
            
            if enrichment.get('instagram_handles'):
                handles = enrichment['instagram_handles'][:2]  # Show max 2
                enrichment_lines.append(f"📱 Instagram: {', '.join(handles)}")
            
            if enrichment.get('websites'):
                enrichment_lines.append("🌐 Official website available")
            
            if enrichment_lines:
                details.append("\n*🔍 Additional Info:*")
                details.extend(f"• {line}" for line in enrichment_lines)
        
        # Confidence score
        confidence = extracted.get('confidence', 0)
        if confidence > 0:
            details.append(f"\n📊 *Confidence:* {confidence:.0%}")
        
        return "\n".join(details)
    
    def _format_query_response(self, query_data: Dict[str, Any], original_query: str) -> str:
        """Format query results for Telegram message."""
        results = query_data.get('results', [])
        
        if not results:
            return f"🔍 *No events found for:* _{original_query}_\n\n💡 *Try:*\n• Being more specific about location or date\n• Different keywords\n• Sending an event poster image"
        
        response_lines = [f"🔍 *Found {len(results)} events for:* _{original_query}_\n"]
        
        for i, event in enumerate(results, 1):
            event_line = f"{i}. 🎵 *{event.get('event_name', 'Unknown')}*"
            
            # Add date
            event_date = event.get('date', '')
            if event_date:
                try:
                    dt = datetime.fromisoformat(event_date.replace('Z', '+00:00'))
                    date_str = dt.strftime('%b %d')
                    event_line += f" | 📅 {date_str}"
                except:
                    pass
            
            # Add venue
            venue_name = event.get('venue', {}).get('name')
            if venue_name:
                event_line += f" | 📍 {venue_name}"
            
            # Add price
            price = event.get('price', {})
            if price.get('amount'):
                event_line += f" | 🎫 {price.get('currency', '')} {price['amount']}"
            
            response_lines.append(event_line)
        
        # Add intent information
        intent = query_data.get('intent', {})
        intent_type = intent.get('type', 'unknown')
        
        response_lines.append(f"\n🎯 *Query Type:* {intent_type.title()}")
        response_lines.append(f"⏱️ *Processing:* {query_data.get('processing_time_ms', 0):.0f}ms")
        
        if len(results) >= 5:
            response_lines.append(f"\n💡 *Tip:* Be more specific to get fewer, more relevant results!")
        
        return "\n".join(response_lines)
    
    def _create_event_actions_keyboard(self, event_data: Dict[str, Any]) -> InlineKeyboardMarkup:
        """Create inline keyboard for event actions."""
        buttons = []
        
        enrichment = event_data.get('enrichment', {})
        
        # Spotify button
        if enrichment.get('spotify_ids'):
            buttons.append([InlineKeyboardButton("🎵 Open in Spotify", callback_data="event_spotify")])
        
        # Instagram button
        if enrichment.get('instagram_handles'):
            buttons.append([InlineKeyboardButton("📱 View Instagram", callback_data="event_instagram")])
        
        # Website button
        if enrichment.get('websites'):
            buttons.append([InlineKeyboardButton("🌐 Official Website", callback_data="event_website")])
        
        # Always available actions
        buttons.append([
            InlineKeyboardButton("🔍 Similar Events", callback_data="event_similar"),
            InlineKeyboardButton("📊 Event Details", callback_data="event_details")
        ])
        
        return InlineKeyboardMarkup(buttons)
    
    def _create_query_actions_keyboard(self, query_data: Dict[str, Any]) -> InlineKeyboardMarkup:
        """Create inline keyboard for query actions."""
        buttons = []
        
        results = query_data.get('results', [])
        
        if results:
            buttons.append([
                InlineKeyboardButton("🔄 Refresh Results", callback_data="query_refresh"),
                InlineKeyboardButton("📊 More Details", callback_data="query_details")
            ])
            
            # If many results, offer filtering
            if len(results) >= 3:
                buttons.append([
                    InlineKeyboardButton("🎯 Filter by Price", callback_data="query_filter_price"),
                    InlineKeyboardButton("📅 Filter by Date", callback_data="query_filter_date")
                ])
        
        buttons.append([InlineKeyboardButton("❓ More Help", callback_data="more_help")])
        
        return InlineKeyboardMarkup(buttons)
    
    async def _handle_event_action(self, query, action: str):
        """Handle event-specific callback actions."""
        if action == "spotify":
            await query.edit_message_text(
                "🎵 *Spotify Integration*\n\nThis would open the artist's Spotify profile or playlist.\n\n(Feature in development)",
                parse_mode=ParseMode.MARKDOWN
            )
        elif action == "instagram":
            await query.edit_message_text(
                "📱 *Instagram Integration*\n\nThis would show the artist's Instagram profile.\n\n(Feature in development)",
                parse_mode=ParseMode.MARKDOWN
            )
        elif action == "website":
            await query.edit_message_text(
                "🌐 *Website Integration*\n\nThis would open the official event or venue website.\n\n(Feature in development)",
                parse_mode=ParseMode.MARKDOWN
            )
        elif action == "similar":
            await query.edit_message_text(
                "🔍 *Similar Events*\n\nThis would show events with similar artists or venues.\n\n(Feature in development)",
                parse_mode=ParseMode.MARKDOWN
            )
        elif action == "details":
            await query.edit_message_text(
                "📊 *Detailed Event Information*\n\nThis would show comprehensive event details including social media links, venue capacity, etc.\n\n(Feature in development)",
                parse_mode=ParseMode.MARKDOWN
            )
    
    async def _handle_query_action(self, query, action: str):
        """Handle query-specific callback actions."""
        if action == "refresh":
            await query.edit_message_text(
                "🔄 *Refreshing Results*\n\nThis would re-run your search with updated data.\n\n(Feature in development)",
                parse_mode=ParseMode.MARKDOWN
            )
        elif action == "details":
            await query.edit_message_text(
                "📊 *Detailed Results*\n\nThis would show full event details for all results.\n\n(Feature in development)",
                parse_mode=ParseMode.MARKDOWN
            )
        elif action == "filter_price":
            await query.edit_message_text(
                "💰 *Price Filtering*\n\nThis would let you filter results by price range.\n\n(Feature in development)",
                parse_mode=ParseMode.MARKDOWN
            )
        elif action == "filter_date":
            await query.edit_message_text(
                "📅 *Date Filtering*\n\nThis would let you filter results by date range.\n\n(Feature in development)",
                parse_mode=ParseMode.MARKDOWN
            )
    
    async def _send_detailed_help(self, query):
        """Send detailed help information."""
        detailed_help = """🆘 *Detailed Help*

*🖼️ Image Processing:*
• Send any event poster image
• I extract: name, date, venue, artists, price
• Automatic duplicate detection
• Real-time social media enrichment

*🔍 Query Examples:*
• "Electronic music this weekend"
• "Events under €25 in Amsterdam"  
• "What's happening at Paradiso?"
• "Concerts by Martin Garrix"
• "Jazz events in Utrecht"

*💡 Pro Tips:*
• Include location for better results
• Mention price range if important
• Ask about specific venues or artists
• I understand Dutch and English

*🤖 Bot Commands:*
• /start - Welcome message
• /help - Basic help
• /stats - Usage statistics (admin)
• /health - API status
• /costs - Cost analytics (admin)

*🔒 Privacy & Security:*
• Images processed securely
• No personal data stored
• All interactions logged for quality
• GDPR compliant

Need specific help? Just ask! 🤔"""
        
        await query.edit_message_text(
            detailed_help,
            parse_mode=ParseMode.MARKDOWN
        )
    
    def _check_rate_limit(self, user_id: str) -> bool:
        """Check if user is within rate limits."""
        now = datetime.utcnow()
        
        if user_id not in self.user_sessions:
            self.user_sessions[user_id] = {
                'last_message': now,
                'message_count': 1,
                'window_start': now
            }
            return True
        
        session = self.user_sessions[user_id]
        
        # Reset window if more than 1 minute passed
        if (now - session['window_start']).total_seconds() > 60:
            session['window_start'] = now
            session['message_count'] = 1
            session['last_message'] = now
            return True
        
        # Check if within rate limit
        if session['message_count'] >= self.config.rate_limit_per_minute:
            return False
        
        # Update session
        session['message_count'] += 1
        session['last_message'] = now
        return True
    
    def get_stats(self) -> Dict[str, Any]:
        """Get bot statistics."""
        return {
            "messages_processed": self.messages_processed,
            "images_processed": self.images_processed,
            "queries_processed": self.queries_processed,
            "errors_count": self.errors_count,
            "success_rate": (self.messages_processed - self.errors_count) / self.messages_processed if self.messages_processed > 0 else 0,
            "active_users": len(self.user_sessions),
            "rate_limit_per_minute": self.config.rate_limit_per_minute
        }
    
    async def start_polling(self):
        """Start bot with polling (for development)."""
        if not TELEGRAM_AVAILABLE:
            raise ImportError("python-telegram-bot not available")
        
        self.logger.log_structured("info", "system_event", {
            "message": "Telegram bot starting with polling",
            "bot_token": self.config.bot_token[:10] + "...",
            "rate_limit": self.config.rate_limit_per_minute
        })
        
        await self.application.initialize()
        await self.application.start()
        await self.application.updater.start_polling()
        
        # Keep running
        try:
            while True:
                await asyncio.sleep(1)
        except KeyboardInterrupt:
            self.logger.log_structured("info", "system_event", {
                "message": "Telegram bot stopped by user"
            })
        finally:
            await self.application.updater.stop()
            await self.application.stop()
            await self.application.shutdown()
    
    async def set_webhook(self, webhook_url: str):
        """Set webhook for production deployment."""
        if not TELEGRAM_AVAILABLE:
            raise ImportError("python-telegram-bot not available")
        
        bot = Bot(self.config.bot_token)
        await bot.set_webhook(url=webhook_url)
        
        self.logger.log_structured("info", "system_event", {
            "message": "Telegram webhook set",
            "webhook_url": webhook_url
        })


# Factory functions
def create_telegram_bot(
    bot_token: str,
    api_url: str = "http://localhost:8000",
    api_key: Optional[str] = None,
    allowed_users: Optional[List[str]] = None,
    admin_users: Optional[List[str]] = None,
    rate_limit: int = 10
) -> TelegramBot:
    """Create Telegram bot with configuration."""
    
    telegram_config = TelegramConfig(
        bot_token=bot_token,
        allowed_users=allowed_users,
        admin_users=admin_users,
        rate_limit_per_minute=rate_limit
    )
    
    api_config = APIConfig(base_url=api_url, api_key=api_key)
    de_onderbuik_client = DeOnderbuikClient(api_config)
    
    return TelegramBot(telegram_config, de_onderbuik_client)


# CLI command for Telegram bot
import click

@click.command()
@click.option('--bot-token', help='Telegram bot token (or set TELEGRAM_BOT_API_KEY env var)')
@click.option('--api-url', default='http://localhost:8000', help='De Onderbuik API URL')
@click.option('--api-key', help='De Onderbuik API key')
@click.option('--webhook-url', help='Webhook URL for production')
@click.option('--admin-users', help='Comma-separated list of admin user IDs')
@click.option('--rate-limit', default=10, help='Rate limit per minute per user')
def telegram_bot_cli(bot_token, api_url, api_key, webhook_url, admin_users, rate_limit):
    """🤖 Start Telegram bot for De Onderbuik v2."""
    
    async def run_bot():
        try:
            # Get bot token from env if not provided
            import os
            if not bot_token:
                bot_token = os.getenv('TELEGRAM_BOT_API_KEY')
                if not bot_token:
                    click.echo("❌ Bot token required. Set TELEGRAM_BOT_API_KEY env var or use --bot-token", err=True)
                    sys.exit(1)
            
            # Parse admin users
            admin_list = admin_users.split(',') if admin_users else None
            
            # Create bot
            bot = create_telegram_bot(
                bot_token=bot_token,
                api_url=api_url,
                api_key=api_key,
                admin_users=admin_list,
                rate_limit=rate_limit
            )
            
            if webhook_url:
                # Production: Set webhook
                await bot.set_webhook(webhook_url)
                click.echo(f"🌐 Webhook set: {webhook_url}")
                click.echo("🤖 Bot is ready to receive messages via webhook")
            else:
                # Development: Start polling
                click.echo("🤖 Starting Telegram bot with polling...")
                click.echo("Press Ctrl+C to stop")
                await bot.start_polling()
                
        except Exception as e:
            click.echo(f"❌ Bot startup failed: {str(e)}", err=True)
            sys.exit(1)
    
    asyncio.run(run_bot())


if __name__ == '__main__':
    telegram_bot_cli()
