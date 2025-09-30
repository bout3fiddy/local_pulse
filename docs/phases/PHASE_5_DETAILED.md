# Phase 5: Web Frontend - Detailed Execution Guide

**Goal:** Public website displaying enriched events

**Prerequisites:**

- ✅ Phase 4 complete (enriched events in database)
- ✅ Railway Volume accessible (for serving poster images)

**Reference:** See [PRODUCTION_ARCHITECTURE.md](../PRODUCTION_ARCHITECTURE.md) - Component 3: Public Website

---

## Step 5.1: Create Frontend Structure (5 min)

```bash
mkdir -p apps/web_frontend/{templates,static}
touch apps/web_frontend/__init__.py
touch apps/web_frontend/main.py
touch apps/web_frontend/routes.py
touch apps/web_frontend/templates/base.html
touch apps/web_frontend/templates/home.html
touch apps/web_frontend/templates/event_detail.html
touch apps/web_frontend/static/styles.css
```

### Step 5.2: Create Main Web App (20 min)

**File:** `apps/web_frontend/main.py`

**Code:**

```python
"""
Web Frontend Service

Purpose:
    Public-facing website displaying enriched events.

Usage:
    poetry run uvicorn apps.web_frontend.main:app --port 8001
"""

import logging

from dotenv import load_dotenv
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from apps.web_frontend import routes
from de_onderbuik.core.database import get_database_pool

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Create app
app = FastAPI(title="Local Pulse Utrecht - Events")

# Mount static files
app.mount("/static", StaticFiles(directory="apps/web_frontend/static"), name="static")

# Templates
templates = Jinja2Templates(directory="apps/web_frontend/templates")

# Database pool
_db_pool = None

@app.on_event("startup")
async def startup():
    global _db_pool
    _db_pool = await get_database_pool()
    logger.info("✅ Web frontend initialized")

@app.on_event("shutdown")
async def shutdown():
    if _db_pool:
        await _db_pool.close()

# Include routes
app.include_router(routes.router)
```

### Step 5.3: Create Routes (30 min)

**File:** `apps/web_frontend/routes.py`

**Code:**

```python
"""
Web Frontend Routes
"""

import logging
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from fastapi.templating import Jinja2Templates

from de_onderbuik.core.database import get_database_pool

logger = logging.getLogger(__name__)
router = APIRouter()
templates = Jinja2Templates(directory="apps/web_frontend/templates")


@router.get("/")
async def home(
    request: Request,
    date_from: Optional[str] = None,
    venue: Optional[str] = None,
    search: Optional[str] = None
):
    """Homepage with event listings."""
    db_pool = await get_database_pool()

    # Build query
    query = """
        SELECT
            e.event_id,
            e.title,
            e.venue_name,
            e.venue_address,
            e.event_date,
            e.event_time,
            e.artists,
            e.enriched_data,
            p.poster_id,
            p.file_path as poster_path
        FROM events e
        JOIN posters p ON e.poster_id = p.poster_id
        WHERE e.event_date >= CURRENT_DATE
        ORDER BY e.event_date ASC, e.event_time ASC
        LIMIT 50
    """

    async with db_pool.acquire() as conn:
        events = await conn.fetch(query)

    return templates.TemplateResponse("home.html", {
        "request": request,
        "events": events,
        "total": len(events)
    })


@router.get("/poster/{poster_id}")
async def serve_poster(poster_id: str):
    """Serve poster image from Railway Volume."""
    db_pool = await get_database_pool()

    async with db_pool.acquire() as conn:
        poster = await conn.fetchrow(
            "SELECT file_path FROM posters WHERE poster_id = $1",
            poster_id
        )

    if not poster:
        raise HTTPException(status_code=404, detail="Poster not found")

    # Serve from volume
    image_path = f"/app/storage/{poster['file_path']}"
    return FileResponse(image_path)
```

### Step 5.4: Create HTML Templates (45 min)

**File:** `apps/web_frontend/templates/base.html`

**Code:**

```html
<!DOCTYPE html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>{% block title %}Local Pulse Utrecht{% endblock %}</title>
    <link rel="stylesheet" href="/static/styles.css" />
  </head>
  <body>
    <header>
      <h1>🎵 Local Pulse Utrecht</h1>
      <p>Discover upcoming events in Utrecht</p>
    </header>

    <main>{% block content %}{% endblock %}</main>

    <footer>
      <p>Powered by Local Pulse | Submit posters via WhatsApp or Telegram</p>
    </footer>
  </body>
</html>
```

**File:** `apps/web_frontend/templates/home.html`

**Code:**

```html
{% extends "base.html" %} {% block content %}
<div class="container">
  <div class="header">
    <h2>Upcoming Events ({{ total }})</h2>
  </div>

  <div class="events-grid">
    {% for event in events %}
    <div class="event-card">
      <div class="poster-container">
        <img src="/poster/{{ event.poster_id }}" alt="{{ event.title }}" />
      </div>
      <div class="event-details">
        <h3>{{ event.title }}</h3>
        <p class="date">
          📅 {{ event.event_date }} {% if event.event_time %}• {{
          event.event_time }}{% endif %}
        </p>
        <p class="venue">📍 {{ event.venue_name }}</p>
        {% if event.artists %}
        <p class="artists">🎸 {{ event.artists|join(', ') }}</p>
        {% endif %}
      </div>
    </div>
    {% endfor %}
  </div>

  {% if not events %}
  <div class="empty-state">
    <p>No upcoming events yet. Submit posters via WhatsApp to get started!</p>
  </div>
  {% endif %}
</div>
{% endblock %}
```

### Step 5.5: Create Styles (30 min)

**File:** `apps/web_frontend/static/styles.css`

**Code:**

```css
/* Local Pulse Utrecht - Styles */

* {
  margin: 0;
  padding: 0;
  box-sizing: border-box;
}

body {
  font-family: "Berkeley Mono", monospace;
  background: #f5f5f5;
  color: #333;
}

header {
  background: #1a1a1a;
  color: white;
  padding: 2rem;
  text-align: center;
}

header h1 {
  font-size: 2rem;
  margin-bottom: 0.5rem;
}

.container {
  max-width: 1200px;
  margin: 2rem auto;
  padding: 0 1rem;
}

.events-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(350px, 1fr));
  gap: 2rem;
  margin-top: 2rem;
}

.event-card {
  background: white;
  border-radius: 8px;
  overflow: hidden;
  box-shadow: 0 2px 8px rgba(0, 0, 0, 0.1);
  transition: transform 0.2s;
}

.event-card:hover {
  transform: translateY(-4px);
  box-shadow: 0 4px 16px rgba(0, 0, 0, 0.15);
}

.poster-container {
  width: 100%;
  height: 300px;
  overflow: hidden;
  background: #eee;
}

.poster-container img {
  width: 100%;
  height: 100%;
  object-fit: cover;
}

.event-details {
  padding: 1.5rem;
}

.event-details h3 {
  font-size: 1.2rem;
  margin-bottom: 0.75rem;
  color: #1a1a1a;
}

.event-details p {
  margin-bottom: 0.5rem;
  font-size: 0.9rem;
  line-height: 1.4;
}

.date {
  color: #e74c3c;
  font-weight: bold;
}

.venue {
  color: #2c3e50;
}

.artists {
  color: #7f8c8d;
  font-size: 0.85rem;
}

.empty-state {
  text-align: center;
  padding: 4rem 2rem;
  color: #7f8c8d;
}

footer {
  text-align: center;
  padding: 2rem;
  color: #7f8c8d;
  margin-top: 4rem;
}

/* Mobile responsive */
@media (max-width: 768px) {
  .events-grid {
    grid-template-columns: 1fr;
  }
}
```

### Step 5.6: Deploy Web Frontend (10 min)

**Deploy to Railway:**

```bash
railway up --service web-frontend
```

**Configure:**

- Service name: `local-pulse-web`
- Mount same volume: `poster-storage`
- Connect to same database
- Generate public domain

---

## Testing Checklist

- [ ] ✅ Homepage loads and shows events
- [ ] ✅ Poster images display correctly
- [ ] ✅ Responsive on mobile
- [ ] ✅ Events sorted by date
- [ ] ✅ Empty state shows when no events

---

## Success Criteria

Phase 5 complete when:

✅ Website deployed and accessible  
✅ Events display correctly with poster images  
✅ Mobile-responsive design  
✅ Images served from Railway Volume  
✅ End-to-end test: Submit poster → Enriched → Appears on website

**Time:** 7-10 hours

**Reference:** [PRODUCTION_ARCHITECTURE.md](../PRODUCTION_ARCHITECTURE.md) for display features
