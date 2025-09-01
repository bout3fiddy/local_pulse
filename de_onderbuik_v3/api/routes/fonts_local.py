"""Local font serving with protection (Alternative to GCS).

This is a simpler approach that serves fonts from local storage
with authentication, suitable for smaller deployments.

@module: fonts_local
@requires: fastapi
"""

from fastapi import APIRouter, Request, HTTPException, Response
from fastapi.responses import FileResponse
from pathlib import Path
import hashlib
import logging
from typing import Optional
import os

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/fonts", tags=["fonts"])

# Font directory (keep fonts here but add to .gitignore)
FONT_DIR = Path("protected_fonts/berkeley-mono")

# Allowed font files
ALLOWED_FONTS = {
    "BerkeleyMono-Regular.woff2": "berkeley-mono-regular",
    "BerkeleyMono-Oblique.woff2": "berkeley-mono-oblique",
    "BerkeleyMono-Bold.woff2": "berkeley-mono-bold",
    "BerkeleyMono-Bold-Oblique.woff2": "berkeley-mono-bold-oblique"
}


class LocalFontProtection:
    """Simple font protection for local serving.
    
    @type LocalFontProtection: class
    """
    
    @staticmethod
    def verify_request(request: Request) -> bool:
        """Verify request is authorized.
        
        @param request: FastAPI request
        @type request: Request
        @return: Whether request is authorized
        @rtype: bool
        """
        # Check referer
        referer = request.headers.get("referer", "").lower()
        
        # Allow local development
        if any(host in referer for host in ["localhost", "127.0.0.1", "0.0.0.0"]):
            return True
        
        # Check production domains from environment
        allowed_domains = os.environ.get("ALLOWED_DOMAINS", "").split(",")
        if any(domain in referer for domain in allowed_domains if domain):
            return True
        
        # Check X-Requested-With header (AJAX requests)
        if request.headers.get("X-Requested-With") == "XMLHttpRequest":
            return True
        
        return False
    
    @staticmethod
    def obfuscate_font_name(font_name: str) -> str:
        """Obfuscate font filename for URL.
        
        @param font_name: Original font name
        @type font_name: str
        @return: Obfuscated name
        @rtype: str
        """
        # Create hash-based name to obscure actual font
        hash_obj = hashlib.md5(font_name.encode())
        return hash_obj.hexdigest()[:12]


@router.get("/font/{font_id}")
async def serve_local_font(
    request: Request,
    font_id: str
):
    """Serve protected font from local storage.
    
    @param request: FastAPI request
    @type request: Request
    @param font_id: Font identifier (obfuscated)
    @type font_id: str
    @return: Font file
    @rtype: FileResponse
    """
    # Verify request
    if not LocalFontProtection.verify_request(request):
        logger.warning(
            "Unauthorized font access from %s (referer: %s)",
            request.client.host,
            request.headers.get("referer", "none")
        )
        raise HTTPException(
            status_code=403,
            detail="Access denied"
        )
    
    # Find actual font file
    font_file = None
    for filename, obfuscated in ALLOWED_FONTS.items():
        if obfuscated == font_id or font_id == filename:
            font_file = filename
            break
    
    if not font_file:
        raise HTTPException(
            status_code=404,
            detail="Font not found"
        )
    
    # Check if file exists
    font_path = FONT_DIR / font_file
    if not font_path.exists():
        # Try original location as fallback
        font_path = Path(f"fonts/250901L8NX359W8L/TX-02-4J26KV9W/{font_file}")
        if not font_path.exists():
            logger.error(f"Font file not found: {font_file}")
            raise HTTPException(
                status_code=404,
                detail="Font file not found"
            )
    
    # Log access
    logger.info(
        "Font served: %s to %s",
        font_file,
        request.client.host
    )
    
    return FileResponse(
        path=font_path,
        media_type="font/woff2",
        headers={
            "Cache-Control": "private, max-age=31536000",
            "X-Content-Type-Options": "nosniff",
            "X-Frame-Options": "SAMEORIGIN",
            "Access-Control-Allow-Origin": request.headers.get("origin", "*")
        }
    )


@router.get("/berkeley-mono.css")
async def serve_font_css_local(request: Request):
    """Serve CSS with obfuscated font URLs.
    
    @param request: FastAPI request
    @type request: Request
    @return: CSS content
    @rtype: Response
    """
    # Verify request
    if not LocalFontProtection.verify_request(request):
        raise HTTPException(
            status_code=403,
            detail="Access denied"
        )
    
    # Generate CSS with obfuscated URLs
    base_url = str(request.url).replace("/berkeley-mono.css", "")
    
    css_content = f"""
/* Berkeley Mono - Licensed Font */
/* DO NOT COPY OR REDISTRIBUTE */

@font-face {{
    font-family: 'Berkeley Mono';
    src: url('{base_url}/font/{ALLOWED_FONTS["BerkeleyMono-Regular.woff2"]}') format('woff2');
    font-weight: 400;
    font-style: normal;
    font-display: swap;
}}

@font-face {{
    font-family: 'Berkeley Mono';
    src: url('{base_url}/font/{ALLOWED_FONTS["BerkeleyMono-Oblique.woff2"]}') format('woff2');
    font-weight: 400;
    font-style: italic;
    font-display: swap;
}}

@font-face {{
    font-family: 'Berkeley Mono';
    src: url('{base_url}/font/{ALLOWED_FONTS["BerkeleyMono-Bold.woff2"]}') format('woff2');
    font-weight: 700;
    font-style: normal;
    font-display: swap;
}}

@font-face {{
    font-family: 'Berkeley Mono';
    src: url('{base_url}/font/{ALLOWED_FONTS["BerkeleyMono-Bold-Oblique.woff2"]}') format('woff2');
    font-weight: 700;
    font-style: italic;
    font-display: swap;
}}

/* Primary font application */
body, code, pre, .terminal, .monospace,
input, textarea, select, button {{
    font-family: 'Berkeley Mono', 'Courier New', Courier, monospace !important;
    font-feature-settings: 'liga' 1, 'calt' 1;
    -webkit-font-smoothing: antialiased;
    -moz-osx-font-smoothing: grayscale;
}}

/* Terminal-specific optimizations */
.terminal {{
    font-variant-ligatures: contextual;
    letter-spacing: 0.02em;
}}
"""
    
    return Response(
        content=css_content,
        media_type="text/css",
        headers={
            "Cache-Control": "private, max-age=3600",
            "X-Content-Type-Options": "nosniff"
        }
    )
