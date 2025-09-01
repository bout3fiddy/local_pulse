# Font Protection Guide for Berkeley Mono

## Overview

This guide explains how to securely use your licensed Berkeley Mono font in the De Onderbuik web interface while protecting it from unauthorized access.

## Current Protection Measures

### 1. Server-Side Font Serving

- Fonts are served through an authenticated API endpoint (`/api/fonts/`)
- Direct file access is blocked
- Referer checking prevents hotlinking

### 2. Authentication Layers

- **Referer Validation**: Only serves fonts to requests from authorized domains
- **Token System**: Time-limited tokens for font access (optional)
- **Session Validation**: Can tie font access to authenticated users

### 3. Security Headers

- `Cache-Control: private` - Prevents public caching
- `X-Frame-Options: SAMEORIGIN` - Prevents embedding
- CORS restrictions

## Setup Instructions

### Step 1: Upload Fonts to Google Cloud Storage

```bash
# Set up Google Cloud credentials
export GOOGLE_APPLICATION_CREDENTIALS=path/to/service-account-key.json

# Upload fonts to private GCS bucket
poetry run python scripts/upload_fonts_to_gcs.py
```

### Step 2: Configure Environment Variables

Add to your `.env` file:

```env
# Font Protection
FONT_SECRET=your-strong-random-secret-here
FONT_BUCKET=de-onderbuik-fonts
REQUIRE_FONT_TOKEN=false  # Set to true in production
ALLOWED_FONT_DOMAINS=yourdomain.com,app.yourdomain.com
```

### Step 3: Add Font Directory to .gitignore

Already configured in `.gitignore`:

```
# Licensed fonts - DO NOT COMMIT
fonts/
.font_manifest.json
*.woff
*.woff2
*.otf
*.ttf
```

### Step 4: Register Font Routes

In your main FastAPI app:

```python
from de_onderbuik_v3.api.routes import fonts

app.include_router(fonts.router)
```

## How It Works

### Request Flow

1. **Browser requests page** → Receives HTML with font CSS link
2. **CSS loads** → Points to protected font endpoint
3. **Font request** → Goes through authentication checks:
   - Referer validation
   - Optional token validation
   - Session validation (if implemented)
4. **Font served** → Only if all checks pass

### Protection Levels

#### Level 1: Basic (Development)

- Referer checking
- Private cache headers
- CORS restrictions

#### Level 2: Standard (Staging)

- All of Level 1
- Token-based access
- Rate limiting
- Access logging

#### Level 3: Maximum (Production)

- All of Level 2
- User authentication required
- Font subsetting (only used characters)
- Watermarking/obfuscation
- Legal tracking

## Additional Security Recommendations

### 1. Font Subsetting

Create a custom subset with only the characters you need:

```bash
# Using pyftsubset (install fonttools)
pyftsubset BerkeleyMono-Regular.woff2 \
  --text-file=used-characters.txt \
  --output-file=BerkeleyMono-Regular-subset.woff2
```

### 2. Monitoring

Add logging to track font access:

```python
logger.info(
    "Font access: user=%s font=%s referer=%s",
    user_id,
    font_name,
    request.headers.get("referer")
)
```

### 3. Rate Limiting

Implement rate limiting per IP/session:

```python
from slowapi import Limiter
limiter = Limiter(key_func=get_remote_address)

@router.get("/{font_name}")
@limiter.limit("10/minute")
async def serve_protected_font(...):
    ...
```

### 4. Legal Notice

Add a legal notice in your CSS:

```css
/*
 * Berkeley Mono Font
 * Licensed to: [Your Name/Company]
 * License: LT-02 Developer Font License
 * License Number: 8N61-XYRL-6W9L-J7V4
 * 
 * This font is licensed software. Unauthorized copying,
 * distribution, or use is prohibited and may result in
 * legal action.
 */
```

## Fallback Strategy

If GCS is unavailable, the system falls back to:

1. Cached font data (in memory)
2. Local file system (if available)
3. Web-safe monospace fonts

## Testing Font Protection

```bash
# Test 1: Direct access (should fail)
curl https://yourdomain.com/fonts/BerkeleyMono-Regular.woff2
# Expected: 404 or 403

# Test 2: Without referer (should fail)
curl https://yourdomain.com/api/fonts/BerkeleyMono-Regular.woff2
# Expected: 403 Forbidden

# Test 3: With valid referer (should work)
curl -H "Referer: https://yourdomain.com/" \
     https://yourdomain.com/api/fonts/BerkeleyMono-Regular.woff2
# Expected: Font file

# Test 4: Check CSS endpoint
curl -H "Referer: https://yourdomain.com/" \
     https://yourdomain.com/api/fonts/css/berkeley-mono
# Expected: CSS with @font-face rules
```

## Troubleshooting

### Font Not Loading

1. Check browser console for errors
2. Verify referer header is being sent
3. Check server logs for authentication failures
4. Ensure GCS bucket permissions are correct

### Performance Issues

1. Enable font caching in the application
2. Use CDN for authenticated endpoints
3. Implement font preloading:

```html
<link
  rel="preload"
  href="/api/fonts/BerkeleyMono-Regular.woff2"
  as="font"
  type="font/woff2"
  crossorigin
/>
```

### Legal Compliance

- Keep your license documentation
- Track usage if required by license
- Don't serve fonts to unauthorized domains
- Implement access logging for audit trail

## License Information

Berkeley Mono is licensed under:

- **License Type**: LT-02 Developer Font License
- **License Number**: 8N61-XYRL-6W9L-J7V4
- **Restrictions**: Cannot redistribute, must protect from unauthorized access

## Conclusion

This multi-layered approach provides robust protection for your licensed fonts while maintaining good performance and user experience. The level of protection can be adjusted based on your security requirements and deployment environment.
