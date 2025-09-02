"""Chat message business logic handler.

This module contains the business logic for processing chat messages,
separated from the HTTP layer for better testability and reusability.

@module: chat_handler
@requires: de_onderbuik_v3.ai.graphs.conversation, de_onderbuik_v3.services.session_manager
"""

import logging
from typing import Dict, Any, Callable
from de_onderbuik_v3.ai.graphs.conversation import ConversationGraph
from de_onderbuik_v3.services.session_manager import SessionManager

logger = logging.getLogger(__name__)


class ChatMessageHandler:
    """Handler for chat message business logic.
    
    @type ChatMessageHandler: class
    """
    
    def __init__(self, conversation_graph: ConversationGraph = None, session_manager: SessionManager = None):
        """Initialize the handler.
        
        @param conversation_graph: Optional conversation graph instance
        @type conversation_graph: ConversationGraph
        @param session_manager: Optional session manager instance
        @type session_manager: SessionManager
        """
        self.conversation_graph = conversation_graph or ConversationGraph()
        self.session_manager = session_manager or SessionManager()
    
    async def process(self, data: Dict[str, Any], update_progress: Callable) -> Dict[str, Any]:
        """Process chat message with proper separation of concerns.
        
        @param data: Chat data containing message and session information
        @type data: Dict[str, Any]
        @param update_progress: Progress callback function
        @type update_progress: Callable
        @return: Chat response with citations and suggestions
        @rtype: Dict[str, Any]
        """
        try:
            await update_progress(10)
            
            # Get message and session info
            message = data.get('message', '')
            session_id = data.get('session_id', '')
            user_id = data.get('user_id')
            
            if not message:
                return {
                    "response": "I didn't receive a message. Could you please try again?",
                    "citations": [],
                    "suggestions": []
                }
            
            await update_progress(30)
            
            # Load session history
            session = await self.session_manager.load_session(session_id, user_id)
            
            await update_progress(50)
            
            # Process through conversation graph
            result = await self.conversation_graph.process(
                query=message,
                session_id=session_id,
                user_id=user_id,
                conversation_history=session.messages
            )
            
            await update_progress(80)
            
            # Update session with new conversation
            if result.get("response") and not result.get("error"):
                await self.session_manager.update_session(
                    session_id=session_id,
                    query=message,
                    response=result["response"],
                    context_used=result.get("assembled_context", ""),
                    metadata={
                        "citations": len(result.get("citations", [])),
                        "tokens_used": result.get("tokens_used", 0)
                    }
                )
            
            await update_progress(100)
            
            # Return formatted response
            return {
                "response": result.get("response", "I encountered an issue processing your message."),
                "citations": result.get("citations", []),
                "suggestions": result.get("follow_up_suggestions", [])
            }
            
        except Exception as e:
            logger.error(f"Error processing chat message: {str(e)}")
            return {
                "response": f"I encountered an error: {str(e)}",
                "citations": [],
                "suggestions": ["Try asking about events", "Upload a poster to analyze"]
            }


# Factory function for dependency injection
def get_chat_message_handler() -> ChatMessageHandler:
    """Factory function to create chat message handler.
    
    @return: Chat message handler instance
    @rtype: ChatMessageHandler
    """
    return ChatMessageHandler()


# Standalone function for backward compatibility with job system
async def process_chat_message(data: Dict[str, Any], update_progress: Callable) -> Dict[str, Any]:
    """Standalone function for chat message processing.
    
    This function provides backward compatibility with the existing job system
    while delegating to the proper service handler.
    
    @param data: Chat data
    @type data: Dict[str, Any]
    @param update_progress: Progress callback
    @type update_progress: Callable
    @return: Chat response
    @rtype: Dict[str, Any]
    """
    handler = get_chat_message_handler()
    return await handler.process(data, update_progress)
