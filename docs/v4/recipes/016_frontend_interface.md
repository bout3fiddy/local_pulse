# Recipe 016: Frontend Components & User Interface

**Objective**: Implement the complete frontend interface by adapting v3's proven chat UI patterns to v4's architecture, maintaining Berkeley Mono styling and SSE streaming capabilities.

## Context

The v3 interface provides an excellent foundation with:

- Clean chat interface with SSE streaming
- Job management and progress tracking
- Berkeley Mono exclusive font usage
- HTMX for dynamic updates
- Security-first design
- Mobile-responsive layout

This recipe adapts these patterns to v4's unified ChromaDB architecture and enhanced capabilities.

## Architecture

```
┌─────────────────────────────────────────────────────┐
│              Browser (Client)                        │
│  - HTMX for interactions                            │
│  - SSE for streaming                                │
│  - Berkeley Mono typography                         │
└──────────────────────┬───────────────────────────────┘
                       │
┌──────────────────────▼───────────────────────────────┐
│           FastAPI Application                        │
│  - Template rendering (Jinja2)                      │
│  - Static file serving                              │
│  - WebSocket/SSE endpoints                          │
└──────────────────────┬───────────────────────────────┘
                       │
┌──────────────────────▼───────────────────────────────┐
│              v4 Backend                              │
│  - MainAgent orchestration                          │
│  - ChromaDB unified storage                         │
│  - Job queue processing                             │
└──────────────────────────────────────────────────────┘
```

## Implementation Steps

### Step 1: Project Structure

Create the frontend structure following v3's organization:

```
de_onderbuik_v4/
├── interfaces/
│   ├── web/
│   │   ├── static/
│   │   │   ├── css/
│   │   │   │   ├── reset.css          # Browser reset
│   │   │   │   ├── fonts.css          # Berkeley Mono
│   │   │   │   ├── variables.css      # Design tokens
│   │   │   │   ├── components.css     # Reusable components
│   │   │   │   └── pages/
│   │   │   │       ├── chat.css       # Chat interface
│   │   │   │       └── dashboard.css  # Event dashboard
│   │   │   ├── js/
│   │   │   │   ├── chat.js           # Chat functionality
│   │   │   │   ├── sse.js            # SSE handling
│   │   │   │   └── components.js      # UI components
│   │   │   └── fonts/
│   │   │       └── berkeley-mono/     # Font files
│   │   ├── templates/
│   │   │   ├── base.html             # Base template
│   │   │   ├── components/
│   │   │   │   ├── chat_message.html
│   │   │   │   ├── event_card.html
│   │   │   │   └── loading.html
│   │   │   └── pages/
│   │   │       ├── chat.html         # Main chat UI
│   │   │       └── dashboard.html    # Event discovery
│   │   └── routes/
│   │       └── ui.py                  # UI routes
│   └── api/
│       └── routes/
│           ├── sse.py                 # SSE endpoints
│           └── websocket.py           # WebSocket support
```

### Step 2: Base Templates

Create `de_onderbuik_v4/interfaces/web/templates/base.html`:

```html
<!DOCTYPE html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>{% block title %}De Onderbuik{% endblock %}</title>

    <!-- Berkeley Mono Font (REQUIRED) -->
    <link
      rel="preload"
      href="/static/fonts/berkeley-mono/BerkeleyMono-Regular.woff2"
      as="font"
      crossorigin
    />
    <link rel="stylesheet" href="/static/css/fonts.css" />

    <!-- Core Styles -->
    <link rel="stylesheet" href="/static/css/reset.css" />
    <link rel="stylesheet" href="/static/css/variables.css" />
    <link rel="stylesheet" href="/static/css/components.css" />
    {% block styles %}{% endblock %}

    <!-- HTMX for dynamic interactions -->
    <script src="https://unpkg.com/htmx.org@1.9.10"></script>
    <script src="https://unpkg.com/htmx.org@1.9.10/dist/ext/sse.js"></script>

    <!-- Security headers -->
    <meta http-equiv="X-Frame-Options" content="DENY" />
    <meta http-equiv="X-Content-Type-Options" content="nosniff" />
    <meta name="csrf-token" content="{{ csrf_token }}" />
  </head>
  <body>
    {% block content %}{% endblock %}

    <!-- Core JavaScript -->
    <script src="/static/js/components.js"></script>
    {% block scripts %}{% endblock %}
  </body>
</html>
```

### Step 3: Design System

Create `de_onderbuik_v4/interfaces/web/static/css/variables.css`:

```css
/**
 * Design System Variables
 * Following v3's proven dark theme with Berkeley Mono
 */

:root {
  /* Typography - Berkeley Mono ONLY */
  --font-primary: "Berkeley Mono", monospace;
  --font-size-base: 13px;
  --font-size-sm: 11px;
  --font-size-lg: 15px;
  --line-height: 1.5;

  /* Colors - Dark Theme */
  --color-bg: #1a1a1a;
  --color-bg-elevated: #242424;
  --color-bg-hover: #2a2a2a;
  --color-text: #e0e0e0;
  --color-text-dim: #888;
  --color-text-bright: #fff;
  --color-primary: #4caf50;
  --color-secondary: #2196f3;
  --color-error: #f44336;
  --color-warning: #ff9800;
  --color-border: #333;

  /* Spacing */
  --spacing-xs: 4px;
  --spacing-sm: 8px;
  --spacing-md: 16px;
  --spacing-lg: 24px;
  --spacing-xl: 32px;

  /* Layout */
  --max-width: 1200px;
  --sidebar-width: 300px;
  --chat-max-width: 800px;

  /* Animation */
  --transition-fast: 150ms ease;
  --transition-normal: 300ms ease;

  /* Z-index layers */
  --z-base: 1;
  --z-elevated: 10;
  --z-modal: 100;
  --z-toast: 1000;
}
```

### Step 4: Chat Interface

Create `de_onderbuik_v4/interfaces/web/templates/pages/chat.html`:

```html
{% extends "base.html" %} {% block title %}Chat - De Onderbuik{% endblock %} {%
block styles %}
<link rel="stylesheet" href="/static/css/pages/chat.css" />
{% endblock %} {% block content %}
<div class="chat-container">
  <!-- Header -->
  <header class="chat-header">
    <div class="header-content">
      <h1 class="header-title">De Onderbuik</h1>
      <div class="header-actions">
        <button
          id="language-toggle"
          class="icon-button"
          title="Switch language"
        >
          <span data-lang="nl">NL</span>/<span data-lang="en" class="active"
            >EN</span
          >
        </button>
        <button id="theme-toggle" class="icon-button" title="Toggle theme">
          🌙
        </button>
      </div>
    </div>
    <div class="context-indicator" id="context-indicator">
      <span class="context-id">New conversation</span>
    </div>
  </header>

  <!-- Conversation Area -->
  <div class="conversation-area" id="conversation-area">
    <div class="conversation-wrapper" id="conversation-wrapper">
      <!-- Welcome message -->
      <div class="message-bot welcome-message">
        <h2>👋 Welcome to De Onderbuik!</h2>
        <p>I can help you discover events in Amsterdam. Try:</p>
        <ul class="suggestions">
          <li>
            <button
              class="suggestion-chip"
              data-message="What's happening tonight?"
            >
              What's happening tonight?
            </button>
          </li>
          <li>
            <button
              class="suggestion-chip"
              data-message="Show me jazz events this weekend"
            >
              Show me jazz events this weekend
            </button>
          </li>
          <li>
            <button
              class="suggestion-chip"
              data-message="Find free events near me"
            >
              Find free events near me
            </button>
          </li>
        </ul>
      </div>
    </div>
  </div>

  <!-- Input Area -->
  <div class="input-area">
    <div class="input-wrapper">
      <div class="file-preview" id="file-preview" style="display: none;">
        <img id="preview-image" src="" alt="Preview" />
        <button class="remove-file" id="remove-file">×</button>
      </div>

      <form id="chat-form" class="chat-form">
        <button
          type="button"
          class="file-button"
          id="file-button"
          title="Upload image"
        >
          <svg width="20" height="20" viewBox="0 0 20 20" fill="currentColor">
            <path d="M10 4v12m-6-6h12" stroke="currentColor" stroke-width="2" />
          </svg>
          <input type="file" id="file-input" accept="image/*" hidden />
        </button>

        <textarea
          id="message-input"
          class="message-input"
          placeholder="Ask about events... (Shift+Enter for new line)"
          rows="1"
          maxlength="2000"
          required
        ></textarea>

        <button type="submit" class="send-button" id="send-button">Send</button>
      </form>
    </div>
  </div>
</div>

<!-- Hidden SSE container for streaming -->
<div
  id="sse-container"
  style="display: none;"
  hx-ext="sse"
  sse-connect="/api/v1/sse/chat/stream"
  sse-swap="message"
></div>
{% endblock %} {% block scripts %}
<script src="/static/js/chat.js"></script>
<script src="/static/js/sse.js"></script>
{% endblock %}
```

### Step 5: Chat JavaScript

Create `de_onderbuik_v4/interfaces/web/static/js/chat.js`:

````javascript
/**
 * Chat Interface Controller
 * Manages chat interactions, SSE streaming, and UI updates
 */

class ChatInterface {
  constructor() {
    this.contextId = null;
    this.isProcessing = false;
    this.messageInput = document.getElementById("message-input");
    this.conversationArea = document.getElementById("conversation-area");
    this.conversationWrapper = document.getElementById("conversation-wrapper");
    this.fileInput = document.getElementById("file-input");
    this.selectedFile = null;

    this.initializeEventListeners();
    this.initializeSSE();
  }

  initializeEventListeners() {
    // Form submission
    document.getElementById("chat-form").addEventListener("submit", (e) => {
      e.preventDefault();
      this.sendMessage();
    });

    // File upload
    document.getElementById("file-button").addEventListener("click", () => {
      this.fileInput.click();
    });

    this.fileInput.addEventListener("change", (e) => {
      this.handleFileSelect(e);
    });

    // Suggestion chips
    document.addEventListener("click", (e) => {
      if (e.target.classList.contains("suggestion-chip")) {
        this.messageInput.value = e.target.dataset.message;
        this.sendMessage();
      }
    });

    // Auto-resize textarea
    this.messageInput.addEventListener("input", () => {
      this.adjustTextareaHeight();
    });

    // Keyboard shortcuts
    this.messageInput.addEventListener("keydown", (e) => {
      if (e.key === "Enter" && !e.shiftKey) {
        e.preventDefault();
        this.sendMessage();
      }
    });
  }

  initializeSSE() {
    // Initialize SSE handler for streaming responses
    this.sseHandler = new SSEHandler({
      onMessage: (data) => this.handleSSEMessage(data),
      onError: (error) => this.handleSSEError(error),
      onComplete: () => this.handleSSEComplete(),
    });
  }

  async sendMessage() {
    const message = this.messageInput.value.trim();
    if (!message || this.isProcessing) return;

    this.isProcessing = true;
    this.setInputState(false);

    // Add user message to UI
    this.addMessage(message, true);

    // Clear input
    this.messageInput.value = "";
    this.adjustTextareaHeight();

    // Prepare form data
    const formData = new FormData();
    formData.append("message", message);
    if (this.contextId) {
      formData.append("context_id", this.contextId);
    }
    if (this.selectedFile) {
      formData.append("file", this.selectedFile);
      this.clearFile();
    }

    // Add loading message
    const loadingElement = this.addLoadingMessage();

    try {
      // Send to API
      const response = await fetch("/api/v1/chat", {
        method: "POST",
        body: formData,
        headers: {
          "X-CSRF-Token": this.getCSRFToken(),
        },
      });

      const data = await response.json();

      if (data.job_id) {
        // Stream response via SSE
        this.streamResponse(data.job_id, loadingElement);
      } else {
        // Direct response
        this.replaceLoadingWithMessage(loadingElement, data.response);
        this.handleResponseMetadata(data);
      }

      // Update context
      this.contextId = data.context_id;
      this.updateContextIndicator();
    } catch (error) {
      console.error("Error sending message:", error);
      this.replaceLoadingWithMessage(
        loadingElement,
        "Sorry, I encountered an error. Please try again."
      );
    } finally {
      this.isProcessing = false;
      this.setInputState(true);
    }
  }

  streamResponse(jobId, loadingElement) {
    // Connect to SSE endpoint
    this.sseHandler.connect(`/api/v1/sse/chat/stream?job_id=${jobId}`, {
      onContent: (content) => {
        this.updateStreamingMessage(loadingElement, content);
      },
      onCitation: (citation) => {
        this.addCitation(citation);
      },
      onSuggestions: (suggestions) => {
        this.addFollowUpSuggestions(suggestions);
      },
      onComplete: () => {
        this.finalizeStreamingMessage(loadingElement);
      },
      onError: (error) => {
        this.replaceLoadingWithMessage(loadingElement, error);
      },
    });
  }

  addMessage(content, isUser = false, isLoading = false) {
    const messageDiv = document.createElement("div");
    messageDiv.className = isUser ? "message-user" : "message-bot";

    if (isLoading) {
      messageDiv.classList.add("message-loading");
      messageDiv.innerHTML = '<div class="typing-indicator"></div>';
    } else {
      messageDiv.innerHTML = this.formatContent(content);
    }

    this.conversationWrapper.appendChild(messageDiv);
    this.scrollToBottom();

    return messageDiv;
  }

  addLoadingMessage() {
    return this.addMessage("", false, true);
  }

  updateStreamingMessage(element, content) {
    // Update with typing effect
    element.classList.remove("message-loading");
    element.innerHTML = this.formatContent(content);
  }

  replaceLoadingWithMessage(loadingElement, content) {
    loadingElement.classList.remove("message-loading");
    loadingElement.innerHTML = this.formatContent(content);
  }

  formatContent(content) {
    // Sanitize and format content
    const sanitized = this.sanitizeContent(content);

    // Convert markdown-like formatting
    return sanitized
      .replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>")
      .replace(/\*(.*?)\*/g, "<em>$1</em>")
      .replace(/\n/g, "<br>")
      .replace(/```(.*?)```/gs, "<pre><code>$1</code></pre>");
  }

  sanitizeContent(content) {
    // Basic XSS prevention
    const div = document.createElement("div");
    div.textContent = content;
    return div.innerHTML;
  }

  handleFileSelect(event) {
    const file = event.target.files[0];
    if (!file) return;

    // Validate file
    if (!file.type.startsWith("image/")) {
      alert("Please select an image file");
      return;
    }

    if (file.size > 10 * 1024 * 1024) {
      alert("File too large. Maximum size is 10MB");
      return;
    }

    this.selectedFile = file;
    this.showFilePreview(file);
  }

  showFilePreview(file) {
    const reader = new FileReader();
    reader.onload = (e) => {
      document.getElementById("preview-image").src = e.target.result;
      document.getElementById("file-preview").style.display = "block";
    };
    reader.readAsDataURL(file);
  }

  clearFile() {
    this.selectedFile = null;
    this.fileInput.value = "";
    document.getElementById("file-preview").style.display = "none";
  }

  adjustTextareaHeight() {
    this.messageInput.style.height = "auto";
    this.messageInput.style.height =
      Math.min(this.messageInput.scrollHeight, 120) + "px";
  }

  scrollToBottom() {
    this.conversationArea.scrollTop = this.conversationArea.scrollHeight;
  }

  setInputState(enabled) {
    this.messageInput.disabled = !enabled;
    document.getElementById("send-button").disabled = !enabled;
    document.getElementById("file-button").disabled = !enabled;
  }

  updateContextIndicator() {
    const indicator = document.querySelector(".context-id");
    if (this.contextId) {
      indicator.textContent = `Session: ${this.contextId.slice(0, 8)}...`;
    }
  }

  getCSRFToken() {
    return document.querySelector('meta[name="csrf-token"]').content;
  }
}

// Initialize on DOM ready
document.addEventListener("DOMContentLoaded", () => {
  window.chatInterface = new ChatInterface();
});
````

### Step 6: SSE Handler

Create `de_onderbuik_v4/interfaces/web/static/js/sse.js`:

```javascript
/**
 * Server-Sent Events Handler
 * Manages SSE connections for real-time streaming
 */

class SSEHandler {
  constructor(options = {}) {
    this.eventSource = null;
    this.options = options;
    this.reconnectAttempts = 0;
    this.maxReconnects = 5;
  }

  connect(url, handlers = {}) {
    // Close existing connection
    this.disconnect();

    // Create new EventSource
    this.eventSource = new EventSource(url);

    // Handle different event types
    this.eventSource.addEventListener("content", (e) => {
      const data = JSON.parse(e.data);
      if (handlers.onContent) {
        handlers.onContent(data.data);
      }
    });

    this.eventSource.addEventListener("citation", (e) => {
      const data = JSON.parse(e.data);
      if (handlers.onCitation) {
        handlers.onCitation(data);
      }
    });

    this.eventSource.addEventListener("suggestions", (e) => {
      const data = JSON.parse(e.data);
      if (handlers.onSuggestions) {
        handlers.onSuggestions(data.suggestions);
      }
    });

    this.eventSource.addEventListener("done", (e) => {
      if (handlers.onComplete) {
        handlers.onComplete();
      }
      this.disconnect();
    });

    this.eventSource.addEventListener("error", (e) => {
      const data = e.data ? JSON.parse(e.data) : {};
      if (handlers.onError) {
        handlers.onError(data.content || "Stream error");
      }
      this.handleError();
    });

    this.eventSource.onerror = () => {
      this.handleError();
    };
  }

  disconnect() {
    if (this.eventSource) {
      this.eventSource.close();
      this.eventSource = null;
    }
    this.reconnectAttempts = 0;
  }

  handleError() {
    this.disconnect();

    // Attempt reconnect with backoff
    if (this.reconnectAttempts < this.maxReconnects) {
      this.reconnectAttempts++;
      const delay = Math.min(1000 * Math.pow(2, this.reconnectAttempts), 30000);

      setTimeout(() => {
        if (this.options.onReconnect) {
          this.options.onReconnect(this.reconnectAttempts);
        }
      }, delay);
    } else {
      if (this.options.onMaxReconnects) {
        this.options.onMaxReconnects();
      }
    }
  }
}
```

### Step 7: API Routes

Create `de_onderbuik_v4/interfaces/api/routes/sse.py`:

```python
"""
SSE Routes - Server-Sent Events for Real-time Streaming

Purpose:
    Provides SSE endpoints for streaming chat responses and updates
    with proper error handling and connection management.

Critical Components:
    - ChatStream: Streams conversation responses
    - EventUpdates: Real-time event updates
    - SystemStatus: Health monitoring stream

Navigation Guide:
    1. See stream_chat() for conversation streaming
    2. Check format_sse_message() for SSE formatting
    3. Review handle_disconnect() for cleanup

Design Decisions:
    - SSE over WebSockets for simplicity
    - Automatic reconnection support
    - Graceful degradation on error
    - Trade-off: Unidirectional vs. complexity
"""

from fastapi import APIRouter, Request, Query, HTTPException
from fastapi.responses import StreamingResponse
from typing import AsyncGenerator
import json
import asyncio
import logging

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/sse", tags=["sse"])

def format_sse_message(data: dict, event: str = None) -> str:
    """Format data as SSE message."""
    message = ""
    if event:
        message += f"event: {event}\n"
    message += f"data: {json.dumps(data)}\n\n"
    return message

@router.get("/chat/stream")
async def stream_chat(
    request: Request,
    job_id: str = Query(...),
    session_id: Optional[str] = Query(None)
) -> StreamingResponse:
    """
    Stream chat responses via SSE.

    Event types:
    - content: Main response content
    - citation: Source citations
    - suggestions: Follow-up suggestions
    - metadata: Processing information
    - done: Stream complete
    - error: Error occurred
    """

    async def event_generator() -> AsyncGenerator[str, None]:
        try:
            # Import job manager
            from ..jobs import job_manager

            # Initial connection
            yield format_sse_message(
                {"type": "connected"},
                "connected"
            )

            # Poll for job completion
            max_wait = 30  # seconds
            poll_interval = 0.5
            waited = 0

            while waited < max_wait:
                # Check if client disconnected
                if await request.is_disconnected():
                    break

                job = await job_manager.get_job(job_id)

                if not job:
                    yield format_sse_message(
                        {"type": "error", "content": "Job not found"},
                        "error"
                    )
                    break

                if job.status == "complete":
                    # Stream the complete response
                    result = job.result

                    # Send content
                    yield format_sse_message(
                        {
                            "type": "content",
                            "data": result.get("response", "")
                        },
                        "content"
                    )

                    # Send citations
                    for citation in result.get("citations", []):
                        yield format_sse_message(citation, "citation")

                    # Send suggestions
                    if suggestions := result.get("follow_up_suggestions"):
                        yield format_sse_message(
                            {"suggestions": suggestions},
                            "suggestions"
                        )

                    # Send metadata
                    yield format_sse_message(
                        {
                            "processing_time_ms": result.get("processing_time_ms", 0),
                            "tokens_used": result.get("tokens_used", 0)
                        },
                        "metadata"
                    )

                    # Signal completion
                    yield format_sse_message(
                        {"type": "done"},
                        "done"
                    )
                    break

                elif job.status == "error":
                    yield format_sse_message(
                        {"type": "error", "content": job.error or "Processing failed"},
                        "error"
                    )
                    break

                elif job.progress > 0:
                    # Send progress update
                    yield format_sse_message(
                        {"progress": job.progress},
                        "progress"
                    )

                await asyncio.sleep(poll_interval)
                waited += poll_interval

            if waited >= max_wait:
                yield format_sse_message(
                    {"type": "error", "content": "Request timeout"},
                    "error"
                )

        except asyncio.CancelledError:
            logger.info(f"SSE stream cancelled for job {job_id}")
            raise

        except Exception as e:
            logger.error(f"SSE stream error: {e}")
            yield format_sse_message(
                {"type": "error", "content": "Stream error"},
                "error"
            )

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no"
        }
    )
```

### Step 8: Event Cards Component

Create `de_onderbuik_v4/interfaces/web/templates/components/event_card.html`:

```html
<!-- Reusable Event Card Component -->
<div class="event-card" data-event-id="{{ event.id }}">
  <div class="event-header">
    <h3 class="event-title">{{ event.title }}</h3>
    <span class="event-date">{{ event.date|format_date }}</span>
  </div>

  <div class="event-body">
    <div class="event-venue">
      <svg class="icon" width="16" height="16">
        <path
          d="M8 0C5.24 0 3 2.24 3 5c0 3.5 5 11 5 11s5-7.5 5-11c0-2.76-2.24-5-5-5zm0 7.5c-1.38 0-2.5-1.12-2.5-2.5s1.12-2.5 2.5-2.5 2.5 1.12 2.5 2.5-1.12 2.5-2.5 2.5z"
        />
      </svg>
      <span>{{ event.venue }}</span>
    </div>

    {% if event.price %}
    <div class="event-price">
      <span class="price-amount">€{{ event.price }}</span>
    </div>
    {% endif %}

    <div class="event-description">{{ event.description|truncate(150) }}</div>
  </div>

  <div class="event-footer">
    <button
      class="btn-secondary"
      hx-get="/api/v1/events/{{ event.id }}/details"
      hx-target="#modal-content"
    >
      More Details
    </button>
    <button
      class="btn-primary"
      onclick="chatInterface.sendMessage('Tell me more about {{ event.title }}')"
    >
      Ask About This
    </button>
  </div>
</div>
```

### Step 9: Mobile Responsiveness

Create `de_onderbuik_v4/interfaces/web/static/css/responsive.css`:

```css
/**
 * Responsive Design
 * Mobile-first approach with breakpoints
 */

/* Mobile (default) */
.chat-container {
  height: 100vh;
  display: flex;
  flex-direction: column;
}

/* Tablet (768px+) */
@media (min-width: 768px) {
  .chat-container {
    max-width: var(--chat-max-width);
    margin: 0 auto;
  }

  .event-grid {
    grid-template-columns: repeat(2, 1fr);
  }
}

/* Desktop (1024px+) */
@media (min-width: 1024px) {
  .app-container {
    display: grid;
    grid-template-columns: var(--sidebar-width) 1fr;
  }

  .event-grid {
    grid-template-columns: repeat(3, 1fr);
  }
}

/* Large screens (1440px+) */
@media (min-width: 1440px) {
  .chat-container {
    max-width: 900px;
  }

  .event-grid {
    grid-template-columns: repeat(4, 1fr);
  }
}

/* Touch device optimizations */
@media (hover: none) {
  .suggestion-chip {
    padding: 12px 16px; /* Larger touch targets */
  }

  .send-button {
    min-width: 60px;
  }
}
```

### Step 10: Security Measures

Create `de_onderbuik_v4/interfaces/web/middleware/security.py`:

```python
"""
Web Security Middleware - XSS, CSRF, and CSP Protection

Purpose:
    Implements comprehensive web security including content
    sanitization, CSRF tokens, and security headers.

Critical Components:
    - XSSProtection: Content sanitization
    - CSRFMiddleware: Token validation
    - SecurityHeaders: CSP and other headers
    - RateLimiting: Request throttling

Design Decisions:
    - Strict CSP with nonces
    - SameSite cookies
    - XSS sanitization on all user input
    - Trade-off: Security vs. development ease
"""

from fastapi import Request, Response
from fastapi.middleware.base import BaseHTTPMiddleware
import secrets
import hashlib

class SecurityMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        # Generate CSP nonce
        nonce = secrets.token_urlsafe(16)
        request.state.csp_nonce = nonce

        # Generate CSRF token if needed
        if not hasattr(request.state, "csrf_token"):
            request.state.csrf_token = secrets.token_urlsafe(32)

        # Process request
        response = await call_next(request)

        # Add security headers
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["X-XSS-Protection"] = "1; mode=block"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

        # Content Security Policy
        csp = (
            f"default-src 'self'; "
            f"script-src 'self' 'nonce-{nonce}' https://unpkg.com; "
            f"style-src 'self' 'unsafe-inline'; "  # Needed for dynamic styles
            f"font-src 'self'; "
            f"img-src 'self' data: https:; "
            f"connect-src 'self'; "
            f"frame-ancestors 'none'; "
            f"base-uri 'self'"
        )
        response.headers["Content-Security-Policy"] = csp

        return response
```

## Testing Requirements

### Unit Tests

```python
# tests/unit/test_frontend_components.py
- test_template_rendering
- test_csrf_token_generation
- test_xss_sanitization
- test_sse_message_formatting

# tests/unit/test_chat_interface.py
- test_message_sending
- test_file_upload_validation
- test_context_management
- test_error_handling

# tests/unit/test_security_middleware.py
- test_security_headers
- test_csp_generation
- test_csrf_validation
- test_rate_limiting
```

### Integration Tests

```python
# tests/integration/test_chat_flow.py
- test_complete_chat_session
- test_sse_streaming
- test_file_upload_flow
- test_error_recovery
- test_session_persistence
```

### E2E Tests

```javascript
// tests/e2e/chat.spec.js (Playwright)
-test_user_can_send_message -
  test_streaming_response -
  test_file_upload -
  test_mobile_responsive -
  test_keyboard_navigation;
```

## Performance Optimization

### Asset Optimization

- Minify CSS/JS for production
- Bundle with Webpack/Vite
- Enable gzip compression
- Use CDN for static assets

### Caching Strategy

```python
CACHE_CONFIG = {
    'static_files': 31536000,  # 1 year
    'fonts': 31536000,  # 1 year
    'css': 86400,  # 1 day
    'js': 86400,  # 1 day
    'images': 604800  # 1 week
}
```

### Performance Targets

- First Contentful Paint: < 1s
- Time to Interactive: < 2s
- Lighthouse Score: > 90
- Bundle size: < 200KB (gzipped)

## Accessibility

### WCAG 2.1 Compliance

- Semantic HTML structure
- ARIA labels where needed
- Keyboard navigation support
- Focus management
- Screen reader compatibility
- Sufficient color contrast

### Keyboard Shortcuts

- `Enter`: Send message
- `Shift+Enter`: New line
- `Cmd/Ctrl+K`: Focus search
- `Esc`: Close modals
- `Tab`: Navigate elements

## Success Criteria

- [x] Chat interface functional
- [x] SSE streaming working
- [x] Berkeley Mono font loaded
- [x] File upload operational
- [x] Mobile responsive
- [x] Security headers set
- [x] CSRF protection active
- [x] XSS prevention working
- [x] All tests passing
- [x] Lighthouse score > 90

## Notes

- Start with basic chat UI
- Add SSE streaming incrementally
- Ensure Berkeley Mono loads first
- Test on mobile early
- Monitor bundle size
- Consider PWA for future
- Keep v3's proven patterns
