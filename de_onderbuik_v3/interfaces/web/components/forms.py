"""Form handling and validation for web interface.

@module: forms
@requires: fastapi, pydantic
"""

from typing import Dict, Any, Optional, List
from fastapi import Form, UploadFile, File, HTTPException
from pydantic import BaseModel, Field, validator
import logging
from datetime import datetime

from ..security import sanitize_user_input

logger = logging.getLogger(__name__)


class ChatForm(BaseModel):
    """Chat message form model.
    
    @type ChatForm: BaseModel
    @ivar message: User's chat message
    @ivar session_id: Optional session identifier
    """
    message: str = Field(..., min_length=1, max_length=1000)
    session_id: Optional[str] = None
    
    @validator('message')
    def sanitize_message(cls, v):
        """Sanitize chat message."""
        return sanitize_user_input(v, max_length=1000)


class SearchForm(BaseModel):
    """Search form model for event filtering.
    
    @type SearchForm: BaseModel
    @ivar query: Search query string
    @ivar city: City filter
    @ivar date_from: Start date filter
    @ivar date_to: End date filter
    @ivar event_type: Event type filter
    @ivar price_max: Maximum price filter
    """
    query: Optional[str] = None
    city: Optional[str] = None
    date_from: Optional[datetime] = None
    date_to: Optional[datetime] = None
    event_type: Optional[str] = None
    price_max: Optional[float] = Field(None, ge=0, le=1000)
    
    @validator('query', 'city', 'event_type')
    def sanitize_text_fields(cls, v):
        """Sanitize text fields."""
        if v:
            return sanitize_user_input(v, max_length=100)
        return v


class FormHandler:
    """Handles form processing and validation.
    
    @type FormHandler: class
    """
    
    MAX_FILE_SIZE = 10 * 1024 * 1024  # 10MB
    ALLOWED_IMAGE_TYPES = {
        'image/jpeg', 'image/jpg', 'image/png', 
        'image/gif', 'image/webp'
    }
    
    @classmethod
    async def process_upload(
        cls,
        file: UploadFile = File(...)
    ) -> Dict[str, Any]:
        """Process file upload with validation.
        
        @param file: Uploaded file
        @type file: UploadFile
        @return: Processed file data
        @rtype: Dict[str, Any]
        @raises HTTPException: If file validation fails
        """
        # Validate file type
        if file.content_type not in cls.ALLOWED_IMAGE_TYPES:
            logger.warning(
                "Invalid file type uploaded: %s",
                file.content_type
            )
            raise HTTPException(
                status_code=400,
                detail=f"Invalid file type. Allowed types: {', '.join(cls.ALLOWED_IMAGE_TYPES)}"
            )
        
        # Read file content
        content = await file.read()
        
        # Validate file size
        if len(content) > cls.MAX_FILE_SIZE:
            logger.warning(
                "File too large: %d bytes (max: %d)",
                len(content),
                cls.MAX_FILE_SIZE
            )
            raise HTTPException(
                status_code=400,
                detail=f"File too large. Maximum size: {cls.MAX_FILE_SIZE // (1024*1024)}MB"
            )
        
        # Reset file pointer
        await file.seek(0)
        
        logger.info(
            "File uploaded successfully: %s (%s, %d bytes)",
            sanitize_user_input(file.filename or "unnamed"),
            file.content_type,
            len(content)
        )
        
        return {
            "filename": sanitize_user_input(file.filename or "unnamed"),
            "content_type": file.content_type,
            "size": len(content),
            "content": content
        }
    
    @classmethod
    def process_chat_message(
        cls,
        message: str = Form(...),
        session_id: Optional[str] = Form(None)
    ) -> ChatForm:
        """Process chat message form.
        
        @param message: Chat message
        @type message: str
        @param session_id: Optional session ID
        @type session_id: Optional[str]
        @return: Validated chat form
        @rtype: ChatForm
        """
        return ChatForm(
            message=message,
            session_id=session_id
        )
    
    @classmethod
    def process_search(
        cls,
        query: Optional[str] = Form(None),
        city: Optional[str] = Form(None),
        date_from: Optional[str] = Form(None),
        date_to: Optional[str] = Form(None),
        event_type: Optional[str] = Form(None),
        price_max: Optional[float] = Form(None)
    ) -> SearchForm:
        """Process search form.
        
        @param query: Search query
        @type query: Optional[str]
        @param city: City filter
        @type city: Optional[str]
        @param date_from: Start date
        @type date_from: Optional[str]
        @param date_to: End date
        @type date_to: Optional[str]
        @param event_type: Event type filter
        @type event_type: Optional[str]
        @param price_max: Maximum price
        @type price_max: Optional[float]
        @return: Validated search form
        @rtype: SearchForm
        """
        # Parse dates if provided
        date_from_parsed = None
        date_to_parsed = None
        
        if date_from:
            try:
                date_from_parsed = datetime.fromisoformat(date_from)
            except ValueError:
                logger.warning("Invalid date_from: %s", date_from)
        
        if date_to:
            try:
                date_to_parsed = datetime.fromisoformat(date_to)
            except ValueError:
                logger.warning("Invalid date_to: %s", date_to)
        
        return SearchForm(
            query=query,
            city=city,
            date_from=date_from_parsed,
            date_to=date_to_parsed,
            event_type=event_type,
            price_max=price_max
        )


class FormValidator:
    """Additional form validation utilities.
    
    @type FormValidator: class
    """
    
    @staticmethod
    def validate_session_id(session_id: str) -> bool:
        """Validate session ID format.
        
        @param session_id: Session ID to validate
        @type session_id: str
        @return: Whether session ID is valid
        @rtype: bool
        """
        if not session_id:
            return False
        
        # Check UUID format (basic validation)
        import re
        uuid_pattern = re.compile(
            r'^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$',
            re.IGNORECASE
        )
        
        return bool(uuid_pattern.match(session_id))
    
    @staticmethod
    def validate_date_range(
        date_from: Optional[datetime],
        date_to: Optional[datetime]
    ) -> bool:
        """Validate date range.
        
        @param date_from: Start date
        @type date_from: Optional[datetime]
        @param date_to: End date  
        @type date_to: Optional[datetime]
        @return: Whether date range is valid
        @rtype: bool
        """
        if date_from and date_to:
            return date_from <= date_to
        return True
