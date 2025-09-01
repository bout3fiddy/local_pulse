"""Protected font serving endpoint.

This module serves licensed fonts with authentication and security measures
to prevent unauthorized access and distribution.

@module: fonts
@requires: google-cloud-storage, fastapi
"""

from fastapi import APIRouter, Request, Response, HTTPException, Depends, Header
from fastapi.responses import StreamingResponse
from google.cloud import storage
from typing import Optional, Dict, Any
import hashlib
import hmac
import time
import json
import logging
from datetime import datetime, timedelta
from pathlib import Path
import io

from ...core.config.settings import settings

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/fonts", tags=["fonts"])

# Font configuration
FONT_BUCKET = "de-onderbuik-fonts"
FONT_MANIFEST_PATH = Path(".font_manifest.json")
FONT_TOKEN_EXPIRY = 3600  # 1 hour

# Cache for font data (in production, use Redis)
font_cache: Dict[str, bytes] = {}


class FontProtection:
    """Font protection and authentication system.
    
    @type FontProtection: class
    """
    
    @staticmethod
    def generate_font_token(
        session_id: str,
        font_name: str,
        expires_in: int = FONT_TOKEN_EXPIRY
    ) -> str:
        """Generate time-limited token for font access.
        
        @param session_id: User session ID
        @type session_id: str
        @param font_name: Font file name
        @type font_name: str
        @param expires_in: Token expiry in seconds
        @type expires_in: int
        @return: Signed token
        @rtype: str
        """
        expires_at = int(time.time()) + expires_in
        
        # Create token payload
        payload = f"{session_id}:{font_name}:{expires_at}"
        
        # Sign with secret
        secret = settings.get("FONT_SECRET", "default-font-secret")
        signature = hmac.new(
            secret.encode(),
            payload.encode(),
            hashlib.sha256
        ).hexdigest()
        
        return f"{payload}:{signature}"
    
    @staticmethod
    def verify_font_token(token: str, font_name: str) -> bool:
        """Verify font access token.
        
        @param token: Token to verify
        @type token: str
        @param font_name: Expected font name
        @type font_name: str
        @return: Whether token is valid
        @rtype: bool
        """
        try:
            parts = token.split(':')
            if len(parts) != 4:
                return False
            
            session_id, token_font, expires_at, signature = parts
            
            # Check font name matches
            if token_font != font_name:
                return False
            
            # Check expiry
            if int(expires_at) < time.time():
                return False
            
            # Verify signature
            payload = f"{session_id}:{token_font}:{expires_at}"
            secret = settings.get("FONT_SECRET", "default-font-secret")
            expected_signature = hmac.new(
                secret.encode(),
                payload.encode(),
                hashlib.sha256
            ).hexdigest()
            
            return hmac.compare_digest(signature, expected_signature)
            
        except Exception as e:
            logger.error(f"Token verification error: {e}")
            return False
    
    @staticmethod
    def check_referer(request: Request) -> bool:
        """Check if request comes from authorized domain.
        
        @param request: FastAPI request
        @type request: Request
        @return: Whether referer is valid
        @rtype: bool
        """
        referer = request.headers.get("referer", "")
        
        # Allow local development
        if "localhost" in referer or "127.0.0.1" in referer:
            return True
        
        # Check production domains
        allowed_domains = settings.get("ALLOWED_FONT_DOMAINS", [])
        return any(domain in referer for domain in allowed_domains)


async def verify_font_access(
    request: Request,
    token: Optional[str] = Header(None, alias="X-Font-Token")
) -> bool:
    """Verify user has access to fonts.
    
    @param request: FastAPI request
    @type request: Request
    @param token: Font access token
    @type token: Optional[str]
    @return: Whether access is granted
    @rtype: bool
    """
    # Check referer
    if not FontProtection.check_referer(request):
        logger.warning(f"Invalid referer: {request.headers.get('referer')}")
        raise HTTPException(
            status_code=403,
            detail="Font access denied - invalid referer"
        )
    
    # In production, also check token
    if settings.get("REQUIRE_FONT_TOKEN", False):
        if not token:
            raise HTTPException(
                status_code=401,
                detail="Font token required"
            )
    
    return True


@router.get("/token/{font_name}")
async def get_font_token(
    request: Request,
    font_name: str,
    session_id: Optional[str] = None
):
    """Get access token for font.
    
    @param request: FastAPI request
    @type request: Request
    @param font_name: Font file name
    @type font_name: str
    @param session_id: Session ID
    @type session_id: Optional[str]
    @return: Font token
    @rtype: Dict[str, Any]
    """
    # Verify user is authenticated (in production)
    # For now, just check referer
    if not FontProtection.check_referer(request):
        raise HTTPException(
            status_code=403,
            detail="Unauthorized domain"
        )
    
    # Generate token
    session_id = session_id or str(request.client.host)
    token = FontProtection.generate_font_token(session_id, font_name)
    
    logger.info(f"Font token generated for {font_name}")
    
    return {
        "token": token,
        "expires_in": FONT_TOKEN_EXPIRY,
        "font_name": font_name
    }


@router.get("/{font_name}")
async def serve_protected_font(
    request: Request,
    font_name: str,
    token: Optional[str] = None,
    authorized: bool = Depends(verify_font_access)
):
    """Serve protected font file.
    
    @param request: FastAPI request
    @type request: Request
    @param font_name: Font file name
    @type font_name: str
    @param token: Optional access token
    @type token: Optional[str]
    @param authorized: Authorization check
    @type authorized: bool
    @return: Font file
    @rtype: StreamingResponse
    """
    # Validate font name (prevent path traversal)
    allowed_fonts = [
        "BerkeleyMono-Regular.woff2",
        "BerkeleyMono-Oblique.woff2",
        "BerkeleyMono-Bold.woff2",
        "BerkeleyMono-Bold-Oblique.woff2"
    ]
    
    if font_name not in allowed_fonts:
        raise HTTPException(
            status_code=404,
            detail="Font not found"
        )
    
    # Check token if provided
    if token and not FontProtection.verify_font_token(token, font_name):
        raise HTTPException(
            status_code=401,
            detail="Invalid or expired token"
        )
    
    # Check cache first
    cache_key = f"font:{font_name}"
    if cache_key in font_cache:
        logger.info(f"Serving {font_name} from cache")
        font_data = font_cache[cache_key]
    else:
        # Load from GCS
        try:
            client = storage.Client()
            bucket = client.bucket(FONT_BUCKET)
            blob = bucket.blob(f"berkeley-mono/{font_name}")
            
            if not blob.exists():
                raise HTTPException(
                    status_code=404,
                    detail="Font not found in storage"
                )
            
            font_data = blob.download_as_bytes()
            
            # Cache for future requests
            font_cache[cache_key] = font_data
            
            logger.info(f"Loaded {font_name} from GCS ({len(font_data):,} bytes)")
            
        except Exception as e:
            logger.error(f"Error loading font from GCS: {e}")
            
            # Fallback: try local file if GCS fails
            local_path = Path(f"fonts/250901L8NX359W8L/TX-02-4J26KV9W/{font_name}")
            if local_path.exists():
                with open(local_path, 'rb') as f:
                    font_data = f.read()
                logger.info(f"Loaded {font_name} from local fallback")
            else:
                raise HTTPException(
                    status_code=500,
                    detail="Font service unavailable"
                )
    
    # Add security headers
    headers = {
        "Cache-Control": "private, max-age=31536000",  # 1 year, private
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "SAMEORIGIN",
        "Content-Disposition": "inline",  # Prevent download prompt
        "Access-Control-Allow-Origin": request.headers.get("origin", "*"),
        "Access-Control-Allow-Credentials": "true"
    }
    
    # Log access for monitoring
    logger.info(
        "Font served: %s to %s (referer: %s)",
        font_name,
        request.client.host,
        request.headers.get("referer", "none")
    )
    
    return StreamingResponse(
        io.BytesIO(font_data),
        media_type="font/woff2",
        headers=headers
    )


@router.get("/css/berkeley-mono")
async def serve_font_css(
    request: Request,
    authorized: bool = Depends(verify_font_access)
):
    """Serve CSS with protected font-face declarations.
    
    @param request: FastAPI request
    @type request: Request
    @param authorized: Authorization check
    @type authorized: bool
    @return: CSS with font-face rules
    @rtype: Response
    """
    # Generate CSS with protected font URLs
    base_url = f"{request.url.scheme}://{request.url.netloc}"
    
    css_content = f"""
/* Berkeley Mono Font Face Definitions */
/* Licensed Font - Do Not Redistribute */

@font-face {{
    font-family: 'Berkeley Mono';
    src: url('{base_url}/api/fonts/BerkeleyMono-Regular.woff2') format('woff2');
    font-weight: 400;
    font-style: normal;
    font-display: swap;
}}

@font-face {{
    font-family: 'Berkeley Mono';
    src: url('{base_url}/api/fonts/BerkeleyMono-Oblique.woff2') format('woff2');
    font-weight: 400;
    font-style: italic;
    font-display: swap;
}}

@font-face {{
    font-family: 'Berkeley Mono';
    src: url('{base_url}/api/fonts/BerkeleyMono-Bold.woff2') format('woff2');
    font-weight: 700;
    font-style: normal;
    font-display: swap;
}}

@font-face {{
    font-family: 'Berkeley Mono';
    src: url('{base_url}/api/fonts/BerkeleyMono-Bold-Oblique.woff2') format('woff2');
    font-weight: 700;
    font-style: italic;
    font-display: swap;
}}

/* Apply Berkeley Mono as primary font */
body, code, pre, .terminal, .monospace {{
    font-family: 'Berkeley Mono', 'Courier New', Courier, monospace !important;
}}
"""
    
    return Response(
        content=css_content,
        media_type="text/css",
        headers={
            "Cache-Control": "private, max-age=3600",  # 1 hour
            "X-Content-Type-Options": "nosniff"
        }
    )
