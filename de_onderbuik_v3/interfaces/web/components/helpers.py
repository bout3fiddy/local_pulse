"""UI helper functions for web interface.

@module: helpers
@requires: fastapi
"""

from typing import Dict, Any, Optional, List
from fastapi import Request
import json
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


class UIHelpers:
    """Helper utilities for UI operations.
    
    @type UIHelpers: class
    """
    
    @staticmethod
    def is_htmx_request(request: Request) -> bool:
        """Check if request is from HTMX.
        
        @param request: FastAPI request
        @type request: Request
        @return: Whether request is from HTMX
        @rtype: bool
        """
        return request.headers.get("HX-Request") == "true"
    
    @staticmethod
    def get_htmx_trigger(request: Request) -> Optional[str]:
        """Get HTMX trigger element ID.
        
        @param request: FastAPI request
        @type request: Request
        @return: Trigger element ID if present
        @rtype: Optional[str]
        """
        return request.headers.get("HX-Trigger")
    
    @staticmethod
    def get_htmx_target(request: Request) -> Optional[str]:
        """Get HTMX target element ID.
        
        @param request: FastAPI request
        @type request: Request
        @return: Target element ID if present
        @rtype: Optional[str]
        """
        return request.headers.get("HX-Target")
    
    @staticmethod
    def create_htmx_response_headers(
        trigger: Optional[str] = None,
        redirect: Optional[str] = None,
        refresh: bool = False,
        retarget: Optional[str] = None,
        reswap: Optional[str] = None
    ) -> Dict[str, str]:
        """Create HTMX response headers.
        
        @param trigger: Event to trigger on client
        @type trigger: Optional[str]
        @param redirect: URL to redirect to
        @type redirect: Optional[str]
        @param refresh: Whether to refresh page
        @type refresh: bool
        @param retarget: New target element
        @type retarget: Optional[str]
        @param reswap: New swap strategy
        @type reswap: Optional[str]
        @return: Headers dict
        @rtype: Dict[str, str]
        """
        headers = {}
        
        if trigger:
            headers["HX-Trigger"] = trigger
        
        if redirect:
            headers["HX-Redirect"] = redirect
        
        if refresh:
            headers["HX-Refresh"] = "true"
        
        if retarget:
            headers["HX-Retarget"] = retarget
        
        if reswap:
            headers["HX-Reswap"] = reswap
        
        return headers
    
    @staticmethod
    def format_sse_message(
        data: Any,
        event: Optional[str] = None,
        id: Optional[str] = None,
        retry: Optional[int] = None
    ) -> str:
        """Format Server-Sent Event message.
        
        @param data: Data to send
        @type data: Any
        @param event: Event type
        @type event: Optional[str]
        @param id: Message ID
        @type id: Optional[str]
        @param retry: Retry interval in ms
        @type retry: Optional[int]
        @return: Formatted SSE message
        @rtype: str
        """
        lines = []
        
        if id:
            lines.append(f"id: {id}")
        
        if event:
            lines.append(f"event: {event}")
        
        if retry is not None:
            lines.append(f"retry: {retry}")
        
        # Handle data serialization
        if isinstance(data, (dict, list)):
            data_str = json.dumps(data, ensure_ascii=False)
        else:
            data_str = str(data)
        
        # Split data by newlines for proper SSE format
        for line in data_str.split('\n'):
            lines.append(f"data: {line}")
        
        # SSE messages end with double newline
        return '\n'.join(lines) + '\n\n'
    
    @staticmethod
    def generate_session_id() -> str:
        """Generate unique session ID.
        
        @return: Session ID
        @rtype: str
        """
        import uuid
        return str(uuid.uuid4())
    
    @staticmethod
    def generate_job_id(prefix: str = "job") -> str:
        """Generate unique job ID.
        
        @param prefix: Job ID prefix
        @type prefix: str
        @return: Job ID
        @rtype: str
        """
        import uuid
        return f"{prefix}_{uuid.uuid4().hex[:8]}"


def format_terminal_output(
    lines: List[str],
    prompt: str = ">",
    timestamp: bool = False
) -> str:
    """Format output for terminal display.
    
    @param lines: Lines to format
    @type lines: List[str]
    @param prompt: Prompt character
    @type prompt: str
    @param timestamp: Whether to add timestamps
    @type timestamp: bool
    @return: Formatted terminal output
    @rtype: str
    
    @example:
        >>> format_terminal_output(["Hello", "World"])
        '> Hello\\n> World'
    """
    formatted_lines = []
    
    for line in lines:
        if timestamp:
            ts = datetime.now().strftime("%H:%M:%S")
            formatted_lines.append(f"[{ts}] {prompt} {line}")
        else:
            formatted_lines.append(f"{prompt} {line}")
    
    return '\n'.join(formatted_lines)


class TerminalAnimations:
    """Terminal animation helpers for TUI.
    
    @type TerminalAnimations: class
    """
    
    # Spinner frames for loading animations
    SPINNERS = {
        'dots': ['⠋', '⠙', '⠹', '⠸', '⠼', '⠴', '⠦', '⠧', '⠇', '⠏'],
        'line': ['-', '\\', '|', '/'],
        'blocks': ['▁', '▂', '▃', '▄', '▅', '▆', '▇', '█', '▇', '▆', '▅', '▄', '▃', '▂'],
        'arrows': ['←', '↖', '↑', '↗', '→', '↘', '↓', '↙'],
        'dots2': ['⣾', '⣽', '⣻', '⢿', '⡿', '⣟', '⣯', '⣷'],
        'bar': ['[    ]', '[■   ]', '[■■  ]', '[■■■ ]', '[■■■■]', '[ ■■■]', '[  ■■]', '[   ■]']
    }
    
    @classmethod
    def get_spinner_frame(cls, spinner_type: str, frame_index: int) -> str:
        """Get spinner frame for animation.
        
        @param spinner_type: Type of spinner
        @type spinner_type: str
        @param frame_index: Current frame index
        @type frame_index: int
        @return: Spinner frame character
        @rtype: str
        """
        frames = cls.SPINNERS.get(spinner_type, cls.SPINNERS['dots'])
        return frames[frame_index % len(frames)]
    
    @staticmethod
    def create_typing_config(
        speed: int = 30,
        cursor: str = "█",
        loop: bool = False
    ) -> Dict[str, Any]:
        """Create Typed.js configuration.
        
        @param speed: Typing speed in ms
        @type speed: int
        @param cursor: Cursor character
        @type cursor: str
        @param loop: Whether to loop
        @type loop: bool
        @return: Typed.js config
        @rtype: Dict[str, Any]
        """
        return {
            "typeSpeed": speed,
            "backSpeed": 0,
            "startDelay": 100,
            "showCursor": True,
            "cursorChar": cursor,
            "loop": loop,
            "contentType": "html"
        }
    
    @staticmethod
    def create_matrix_rain_text(text: str, width: int = 80) -> str:
        """Create Matrix-style rain effect text.
        
        @param text: Text to display
        @type text: str
        @param width: Display width
        @type width: int
        @return: Matrix-style text
        @rtype: str
        """
        import random
        
        # Characters for Matrix effect
        chars = "ｱｲｳｴｵｶｷｸｹｺｻｼｽｾｿﾀﾁﾂﾃﾄﾅﾆﾇﾈﾉﾊﾋﾌﾍﾎﾏﾐﾑﾒﾓﾔﾕﾖﾗﾘﾙﾚﾛﾜﾝ"
        
        lines = []
        for _ in range(3):  # Add 3 lines of Matrix rain above
            line = ''.join(random.choice(chars) for _ in range(width))
            lines.append(line)
        
        # Add the actual text centered
        padding = (width - len(text)) // 2
        lines.append(' ' * padding + text)
        
        # Add 3 lines below
        for _ in range(3):
            line = ''.join(random.choice(chars) for _ in range(width))
            lines.append(line)
        
        return '\n'.join(lines)
