"""
Static File Serving with Proper Security and Caching

Replaces the fake font security with proper static file handling.
"""

import hashlib
import mimetypes
import os
import re
from pathlib import Path
from typing import Dict, Optional

from fastapi import HTTPException, Request, Response
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import logging

logger = logging.getLogger(__name__)


class SecureStaticFiles(StaticFiles):
    """
    Enhanced static file serving with security and performance optimizations.
    """
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.cache_headers = {
            "Cache-Control": "public, max-age=31536000, immutable",
            "X-Content-Type-Options": "nosniff"
        }
        self.font_extensions = {'.woff', '.woff2', '.ttf', '.otf', '.eot'}
        self.image_extensions = {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.svg'}
        self.css_extensions = {'.css'}
        self.js_extensions = {'.js', '.mjs'}
    
    async def get_response(self, path: str, scope) -> Response:
        """
        Override to add security headers and optimized caching.
        """
        try:
            # Get the base response
            response = await super().get_response(path, scope)
            
            # Add security headers
            self._add_security_headers(response, path)
            
            # Add caching headers based on file type
            self._add_cache_headers(response, path)
            
            return response
            
        except HTTPException as e:
            # Log 404s for monitoring
            if e.status_code == 404:
                logger.warning(f"Static file not found: {path}")
            raise


class FontHandler:
    """
    Secure font file serving without fake security theater.
    """
    
    def __init__(self, fonts_directory: Path):
        self.fonts_dir = Path(fonts_directory)
        self.supported_formats = {
            '.woff2': 'font/woff2',
            '.woff': 'font/woff',
            '.ttf': 'font/ttf',
            '.otf': 'font/otf'
        }
    
    async def serve_font(self, filename: str, request: Request) -> Response:
        """
        Serve font files with proper caching and security.
        
        Args:
            filename: Font filename to serve
            request: FastAPI request object
            
        Returns:
            FileResponse with appropriate headers
            
        Raises:
            HTTPException: If font not found or invalid
        """
        
        # Security: Validate filename
        if not self._is_safe_filename(filename):
            logger.warning(f"Unsafe font filename requested: {filename}")
            raise HTTPException(404, "Font not found")
        
        file_path = self.fonts_dir / filename
        
        # Security: Prevent directory traversal
        try:
            resolved_path = file_path.resolve()
            if not resolved_path.is_relative_to(self.fonts_dir.resolve()):
                logger.warning(f"Directory traversal attempt: {filename}")
                raise HTTPException(404, "Font not found")
        except (OSError, ValueError):
            raise HTTPException(404, "Font not found")
        
        if not file_path.exists():
            logger.info(f"Font file not found: {filename}")
            raise HTTPException(404, "Font not found")
        
        # Determine MIME type
        file_ext = file_path.suffix.lower()
        media_type = self.supported_formats.get(file_ext, 'application/octet-stream')
        
        # Generate ETag for caching
        etag = await self._generate_etag(file_path)
        
        # Check if client has cached version
        if_none_match = request.headers.get('if-none-match')
        if if_none_match and if_none_match.strip('"') == etag:
            return Response(status_code=304)
        
        # Prepare headers
        headers = {
            "Cache-Control": "public, max-age=31536000, immutable",
            "ETag": f'"{etag}"',
            "X-Content-Type-Options": "nosniff",
            "Access-Control-Allow-Origin": "*",  # Fonts can be cross-origin
            "Vary": "Accept-Encoding"
        }
        
        logger.debug(f"Serving font: {filename} ({media_type})")
        
        return FileResponse(
            file_path,
            media_type=media_type,
            headers=headers
        )
    
    def _is_safe_filename(self, filename: str) -> bool:
        """
        Validate filename for security.
        
        Args:
            filename: Filename to validate
            
        Returns:
            True if filename is safe
        """
        # Basic checks
        if not filename or '..' in filename or '/' in filename or '\\' in filename:
            return False
        
        # Check extension
        file_ext = Path(filename).suffix.lower()
        if file_ext not in self.supported_formats:
            return False
        
        # Check for suspicious patterns
        suspicious_patterns = [
            r'[<>:"|?*]',  # Invalid filename characters
            r'^\.',        # Hidden files
            r'\.php$',     # Executable extensions
            r'\.exe$',
            r'\.bat$',
            r'\.sh$'
        ]
        
        for pattern in suspicious_patterns:
            if re.search(pattern, filename, re.IGNORECASE):
                return False
        
        return True
    
    async def _generate_etag(self, file_path: Path) -> str:
        """
        Generate ETag for file caching.
        
        Args:
            file_path: Path to file
            
        Returns:
            ETag hash string
        """
        try:
            # Use file stats for ETag (faster than content hash)
            stat = file_path.stat()
            etag_source = f"{stat.st_mtime}-{stat.st_size}"
            return hashlib.md5(etag_source.encode()).hexdigest()
        except OSError:
            # Fallback to content hash
            with open(file_path, 'rb') as f:
                content = f.read()
                return hashlib.md5(content).hexdigest()


class AssetOptimizer:
    """
    Optimize static assets for production.
    """
    
    @staticmethod
    def add_security_headers(response: Response, file_path: str) -> None:
        """
        Add appropriate security headers based on file type.
        
        Args:
            response: FastAPI response object
            file_path: Path to the file being served
        """
        file_ext = Path(file_path).suffix.lower()
        
        # Common security headers
        response.headers["X-Content-Type-Options"] = "nosniff"
        
        # File-type specific headers
        if file_ext in {'.js', '.mjs'}:
            response.headers["X-Content-Type-Options"] = "nosniff"
            # Don't allow JS files to be embedded in other sites
            response.headers["X-Frame-Options"] = "DENY"
            
        elif file_ext == '.css':
            response.headers["X-Content-Type-Options"] = "nosniff"
            
        elif file_ext in {'.woff', '.woff2', '.ttf', '.otf'}:
            # Fonts can be cross-origin
            response.headers["Access-Control-Allow-Origin"] = "*"
            
        elif file_ext in {'.jpg', '.jpeg', '.png', '.gif', '.webp', '.svg'}:
            # Images should not be executable
            response.headers["X-Content-Type-Options"] = "nosniff"
    
    @staticmethod
    def add_cache_headers(response: Response, file_path: str) -> None:
        """
        Add appropriate caching headers based on file type.
        
        Args:
            response: FastAPI response object  
            file_path: Path to the file being served
        """
        file_ext = Path(file_path).suffix.lower()
        
        if file_ext in {'.woff', '.woff2', '.ttf', '.otf'}:
            # Fonts - long cache (1 year)
            response.headers["Cache-Control"] = "public, max-age=31536000, immutable"
            
        elif file_ext in {'.css', '.js', '.mjs'}:
            # CSS/JS - medium cache with validation
            response.headers["Cache-Control"] = "public, max-age=86400, must-revalidate"
            
        elif file_ext in {'.jpg', '.jpeg', '.png', '.gif', '.webp'}:
            # Images - long cache
            response.headers["Cache-Control"] = "public, max-age=2592000"  # 30 days
            
        else:
            # Default - short cache
            response.headers["Cache-Control"] = "public, max-age=3600"  # 1 hour


# Export configured handlers
def create_font_handler() -> FontHandler:
    """Create font handler with proper fonts directory."""
    fonts_dir = Path(__file__).parent.parent / "static" / "fonts"
    return FontHandler(fonts_dir)


def create_secure_static_files(directory: str) -> SecureStaticFiles:
    """Create secure static files handler."""
    return SecureStaticFiles(directory=directory, html=False)
