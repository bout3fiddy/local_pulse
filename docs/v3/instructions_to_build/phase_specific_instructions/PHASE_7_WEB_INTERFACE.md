# Phase 7: Web Interface — Code Directives (TUI Edition)

## Objective

Build a lightweight, responsive web interface with a retro Terminal User Interface (TUI) aesthetic using HTMX for interactivity and SSE for real-time streaming, providing an intuitive yet nostalgic event discovery experience.

## Critical Decisions & Rationale

### 1. HTMX-First Architecture with Async Task Handling

**Directive**: Use HTMX for dynamic interactions without heavy JavaScript frameworks, with proper asynchronous patterns for long-running tasks.

```python
# FastAPI HTMX integration with async task handling:
from fastapi import FastAPI, Request, Form, UploadFile, BackgroundTasks
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates
import uuid
import asyncio
from typing import Dict

app = FastAPI()
templates = Jinja2Templates(directory="templates")

# In-memory job storage (use Redis in production)
job_storage: Dict[str, dict] = {}

class HTMXEndpoints:
    @app.get("/", response_class=HTMLResponse)
    async def home(request: Request):
        """Main page with HTMX setup."""
        return templates.TemplateResponse("index.html", {
            "request": request,
            "title": "De Onderbuik - Event Discovery Terminal"
        })

    @app.post("/upload-poster", response_class=HTMLResponse)
    async def initiate_upload(request: Request,
                              file: UploadFile,
                              background_tasks: BackgroundTasks):
        """Initiate poster upload as background job."""

        # Generate job ID
        job_id = str(uuid.uuid4())

        # Store initial job status
        job_storage[job_id] = {
            "status": "processing",
            "progress": 0,
            "result": None
        }

        # Start background processing
        background_tasks.add_task(process_poster_async, file, job_id)

        # Return processing partial with polling trigger
        return templates.TemplateResponse("partials/processing_job.html", {
            "request": request,
            "job_id": job_id,
            "job_type": "poster_upload"
        })

    @app.get("/job-status/{job_id}", response_class=HTMLResponse)
    async def check_job_status(request: Request, job_id: str):
        """Check status of async job and return appropriate partial."""

        job = job_storage.get(job_id)

        if not job:
            return templates.TemplateResponse("partials/job_error.html", {
                "request": request,
                "error": "Job not found"
            })

        if job["status"] == "processing":
            # Still processing, return progress partial
            return templates.TemplateResponse("partials/processing_job.html", {
                "request": request,
                "job_id": job_id,
                "progress": job["progress"]
            })

        elif job["status"] == "complete":
            # Job complete, return result partial
            result = job["result"]
            # Clean up job storage
            del job_storage[job_id]

            return templates.TemplateResponse("partials/upload_result.html", {
                "request": request,
                "context": result["context"],
                "metadata": result["metadata"],
                "processing_time": result["processing_time_ms"]
            })

        elif job["status"] == "error":
            # Job failed, return error partial
            error = job.get("error", "Unknown error")
            del job_storage[job_id]

            return templates.TemplateResponse("partials/job_error.html", {
                "request": request,
                "error": error
            })

    @app.post("/chat/initiate", response_class=HTMLResponse)
    async def initiate_chat(request: Request, message: str = Form(...)):
        """Initiate chat stream and redirect to SSE endpoint."""

        # Generate session ID for this chat stream
        session_id = str(uuid.uuid4())

        # Store message for the stream endpoint
        job_storage[session_id] = {"query": message}

        # Return response with HX-Redirect header to SSE endpoint
        response = HTMLResponse("")
        response.headers["HX-Redirect"] = f"/chat/stream?session_id={session_id}"
        return response

    @app.get("/search-suggestions")
    async def search_suggestions(query: str, request: Request):
        """Live search suggestions with TUI styling."""

        if len(query) < 3:
            return HTMLResponse("")

        suggestions = await get_suggestions(query)

        return templates.TemplateResponse("partials/suggestions.html", {
            "request": request,
            "suggestions": suggestions
        })

async def process_poster_async(file: UploadFile, job_id: str):
    """Process poster upload in background."""
    try:
        # Simulate processing stages
        for progress in [25, 50, 75]:
            job_storage[job_id]["progress"] = progress
            await asyncio.sleep(1)  # Simulate work

        # Process the actual poster
        result = await process_poster(file)

        job_storage[job_id] = {
            "status": "complete",
            "result": {
                "context": result.context,
                "metadata": result.metadata,
                "processing_time_ms": result.processing_time_ms
            }
        }
    except Exception as e:
        job_storage[job_id] = {
            "status": "error",
            "error": str(e)
        }
```

**Why HTMX with Async Patterns**:

- No build step required
- Progressive enhancement
- Prevents server timeouts on long operations
- Better user experience with progress indicators
- Server-side rendering
- SEO friendly

**Alternatives Considered**:

- React/Vue: Too heavy for TUI aesthetic
- Vanilla JS: More code to maintain
- Alpine.js: Less powerful than HTMX

**Recommendation**: HTMX for all interactions, async job patterns for long-running tasks, minimal vanilla JS only where necessary.

### 2. Template Structure with Terminal CSS

**Directive**: Use Jinja2 templates with Terminal CSS for authentic TUI aesthetic. ALL interfaces MUST use monospaced fonts.

**Production Note**: All external CSS and JavaScript assets (including Terminal CSS, Typed.js, and any other libraries) MUST either be self-hosted or include Subresource Integrity (SRI) integrity hashes in production deployments for security.

```html
<!-- templates/base.html -->
<!DOCTYPE html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>{% block title %}De Onderbuik Terminal{% endblock %}</title>

    <!-- Terminal CSS for TUI aesthetic -->
    <!-- Production: Self-host or add integrity hash -->
    <link
      rel="stylesheet"
      href="https://unpkg.com/terminal.css@0.7.4/dist/terminal.min.css"
      integrity="sha384-XXXXX"
      crossorigin="anonymous"
    />

    <!-- HTMX -->
    <script
      src="https://unpkg.com/htmx.org@1.9.10"
      integrity="sha384-XXXXX"
      crossorigin="anonymous"
    ></script>
    <script
      src="https://unpkg.com/htmx.org/dist/ext/sse.js"
      integrity="sha384-XXXXX"
      crossorigin="anonymous"
    ></script>

    <!-- Typed.js for typing animation -->
    <!-- Source: https://mattboldt.com/demos/typed-js/ -->
    <script
      src="https://unpkg.com/typed.js@2.1.0/dist/typed.umd.js"
      integrity="sha384-XXXXX"
      crossorigin="anonymous"
    ></script>

    <!-- Custom TUI styles -->
    <style>
      {% block styles %}{% endblock %}

      /* Enforce monospace font throughout */
      * {
        font-family: 'Courier New', Courier, monospace !important;
      }

      body {
        background-color: #000;
        color: #00ff00;
        padding: 20px;
      }

      /* Terminal-style containers */
      .terminal-window {
        border: 2px solid #00ff00;
        padding: 10px;
        margin: 10px 0;
        background-color: #0a0a0a;
      }

      .terminal-header {
        border-bottom: 1px solid #00ff00;
        padding-bottom: 5px;
        margin-bottom: 10px;
        color: #00ff00;
      }

      /* HTMX indicators */
      .htmx-indicator {
        display: none;
        color: #ffff00;
      }
      .htmx-request .htmx-indicator {
        display: inline-block;
      }
      .htmx-indicator::before {
        content: "[PROCESSING] ";
      }

      /* TUI-style buttons */
      button, .btn {
        background: none;
        border: 1px solid #00ff00;
        color: #00ff00;
        padding: 2px 8px;
        cursor: pointer;
        font-family: inherit;
      }

      button:hover, .btn:hover {
        background-color: #00ff00;
        color: #000;
      }

      button:before { content: "[ "; }
      button:after { content: " ]"; }

      /* Input fields */
      input[type="text"], input[type="file"], textarea, select {
        background-color: #0a0a0a;
        border: 1px solid #00ff00;
        color: #00ff00;
        padding: 4px;
        font-family: inherit;
      }

      /* Smooth transitions */
      .htmx-swapping {
        opacity: 0;
        transition: opacity 200ms ease-in;
      }
      .htmx-added {
        opacity: 0;
      }
      .htmx-settling {
        opacity: 1;
        transition: opacity 200ms ease-out;
      }

      /* Typing cursor */
      .typed-cursor {
        color: #00ff00;
        animation: blink 1s infinite;
      }

      @keyframes blink {
        0%, 50% { opacity: 1; }
        51%, 100% { opacity: 0; }
      }
    </style>
  </head>
  <body>
    <div class="terminal-window">
      <div class="terminal-header">
        ╔══════════════════════════════════════════════════════════╗ ║ DE
        ONDERBUIK EVENT DISCOVERY TERMINAL v3.0 ║
        ╚══════════════════════════════════════════════════════════╝
      </div>

      <nav>{% include "partials/navigation.html" %}</nav>

      <main id="main-content">{% block content %}{% endblock %}</main>
    </div>

    <div id="notifications" style="position: fixed; bottom: 20px; right: 20px;">
      <!-- HTMX will inject notifications here -->
    </div>

    {% block scripts %}{% endblock %}
  </body>
</html>

<!-- templates/index.html -->
{% extends "base.html" %} {% block content %}
<div class="terminal-window">
  <div class="terminal-header">[MAIN INTERFACE]</div>

  <!-- Upload Section -->
  <div class="terminal-window">
    <div class="terminal-header">[POSTER UPLOAD]</div>

    <form
      hx-post="/upload-poster"
      hx-target="#results"
      hx-indicator="#upload-spinner"
      enctype="multipart/form-data"
    >
      <div
        style="border: 1px dashed #00ff00; padding: 20px; text-align: center;"
      >
        <input
          type="file"
          name="file"
          accept="image/*"
          id="file-input"
          style="display: block; margin: 10px auto;"
        />

        <p>▲ SELECT IMAGE FILE ▲</p>
        <p style="font-size: 0.8em; color: #008800;">
          Supported: JPG, PNG, GIF (Max: 10MB)
        </p>
      </div>

      <div id="upload-spinner" class="htmx-indicator">
        <pre>
[■□□□□□□□□□] Processing...
        </pre>
      </div>

      <button type="submit" style="margin-top: 10px;">UPLOAD</button>
    </form>
  </div>

  <!-- Chat Section -->
  <div class="terminal-window" style="margin-top: 20px;">
    <div class="terminal-header">[CHAT INTERFACE]</div>

    <div
      id="chat-messages"
      style="height: 400px; overflow-y: auto; padding: 10px; border: 1px solid #00ff00; margin-bottom: 10px;"
      hx-ext="sse"
    >
      <div style="color: #008800;">
        > System: Ready for queries. Type 'help' for commands.
      </div>
    </div>

    <form hx-post="/chat/initiate" hx-indicator="#chat-spinner">
      <div style="display: flex; gap: 10px;">
        <span style="color: #00ff00;">$</span>
        <input
          type="text"
          name="message"
          placeholder="Enter query..."
          autocomplete="off"
          style="flex: 1;"
          hx-get="/search-suggestions"
          hx-trigger="keyup changed delay:300ms"
          hx-target="#suggestions"
        />

        <button type="submit">SEND</button>
      </div>

      <div id="suggestions" style="margin-top: 5px;"></div>

      <div id="chat-spinner" class="htmx-indicator">> Processing query...</div>
    </form>
  </div>
</div>

<!-- Results Section -->
<div id="results" style="margin-top: 20px;">
  <!-- Upload results will be inserted here -->
</div>
{% endblock %}
```

**Why Terminal CSS + Monospace**:

- Authentic terminal aesthetic
- Lightweight and performant
- No complex build process
- Nostalgic user experience
- Clear visual hierarchy

### 3. Server-Sent Events with Typing Animation

**Directive**: Implement SSE for real-time response streaming with typing animation for TUI feel.

```python
# SSE implementation with proper initiation:
from fastapi import Response, Query
from typing import AsyncGenerator
import asyncio
import json
import bleach  # For HTML sanitization

class SSEStreamer:
    @app.get("/chat/stream")
    async def chat_stream(session_id: str = Query(...)):
        """Stream chat responses via SSE after initiation."""

        # Retrieve the query from storage
        session_data = job_storage.get(session_id)
        if not session_data:
            return Response("Session not found", status_code=404)

        query = session_data["query"]
        # Clean up session storage
        del job_storage[session_id]

        async def event_generator() -> AsyncGenerator:
            # Send initial status
            yield self.format_sse({
                "type": "status",
                "content": "> Thinking...",
                "typing_speed": 50
            })

            # Process query and stream response
            async for chunk in process_query_stream(query, session_id):
                # CRITICAL: Sanitize all user-influenced content
                sanitized_content = bleach.clean(
                    chunk.content,
                    tags=['b', 'i', 'code', 'pre', 'br'],
                    attributes={},
                    strip=True
                )

                if chunk.type == "content":
                    yield self.format_sse({
                        "type": "content",
                        "data": sanitized_content,
                        "typing_speed": 30  # Typing speed in ms
                    })
                elif chunk.type == "citation":
                    yield self.format_sse({
                        "type": "citation",
                        "data": sanitized_content
                    })
                elif chunk.type == "suggestion":
                    yield self.format_sse({
                        "type": "suggestion",
                        "data": sanitized_content
                    })

            # Send completion signal
            yield self.format_sse({"type": "done"})

        return Response(
            event_generator(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "X-Accel-Buffering": "no",  # Disable Nginx buffering
                "Connection": "keep-alive"
            }
        )

    def format_sse(self, data: dict) -> str:
        """Format data as SSE message."""

        # SSE format: "data: {json}\n\n"
        message = f"data: {json.dumps(data)}\n\n"

        # Add event type if specified
        if data.get("type"):
            message = f"event: {data['type']}\n{message}"

        return message

    @app.websocket("/ws/chat")
    async def websocket_fallback(websocket: WebSocket):
        """WebSocket fallback for older browsers."""

        await websocket.accept()

        try:
            while True:
                # Receive message
                data = await websocket.receive_text()
                query = json.loads(data)["query"]

                # Sanitize query
                query = bleach.clean(query, strip=True)

                # Stream response
                async for chunk in process_query_stream(query):
                    await websocket.send_json({
                        "type": chunk.type,
                        "data": bleach.clean(chunk.content, strip=True),
                        "typing_speed": 30
                    })

                # Send completion
                await websocket.send_json({"type": "done"})

        except WebSocketDisconnect:
            pass
```

**Client-side Typed.js Integration with Terminal CSS**:

Based on [Typed.js documentation](https://mattboldt.com/demos/typed-js/), here's how to integrate typing animations with our TUI aesthetic:

```javascript
// In templates/partials/chat_setup.html
<script>
// Installation options (choose one for production):
// npm install typed.js
// yarn add typed.js
// bower install typed.js
// Or use CDN as shown in base.html

// Terminal-style Typed.js configuration
const terminalTypedConfig = {
    typeSpeed: 30,        // Terminal-authentic typing speed
    backSpeed: 0,         // Instant deletion (terminal-style)
    startDelay: 100,      // Small delay before typing starts
    showCursor: true,     // Show terminal cursor
    cursorChar: '█',      // Block cursor for terminal aesthetic
    loop: false,          // Don't loop messages
    contentType: 'html',  // Allow HTML content (pre-sanitized)

    // Terminal-specific callbacks
    onStringTyped: function(arrayPos, self) {
        // Add terminal beep sound effect (optional)
        // playTerminalSound();
    }
};

// Handle SSE messages with typing animation
const eventSource = new EventSource('/chat/stream?session_id=' + sessionId);

eventSource.addEventListener('content', function(event) {
    const data = JSON.parse(event.data);
    const messageDiv = document.createElement('div');
    messageDiv.className = 'assistant-message terminal-typed';
    messageDiv.id = 'message-' + Date.now();

    // Add terminal prompt prefix
    const promptSpan = document.createElement('span');
    promptSpan.style.color = '#00ff00';
    promptSpan.textContent = '> System: ';
    messageDiv.appendChild(promptSpan);

    // Add typing container
    const typedSpan = document.createElement('span');
    typedSpan.id = 'typed-' + Date.now();
    messageDiv.appendChild(typedSpan);

    document.getElementById('chat-messages').appendChild(messageDiv);

    // Initialize Typed.js with terminal config
    new Typed('#' + typedSpan.id, {
        strings: [data.data],
        typeSpeed: data.typing_speed || terminalTypedConfig.typeSpeed,
        showCursor: terminalTypedConfig.showCursor,
        cursorChar: terminalTypedConfig.cursorChar,
        contentType: terminalTypedConfig.contentType,
        onComplete: function(self) {
            // Keep cursor blinking for 2 seconds then remove
            setTimeout(() => {
                self.cursor.remove();
            }, 2000);
        }
    });
});

// Terminal command typing effect for user input preview
function typeUserCommand(inputElement) {
    const command = inputElement.value;
    const previewDiv = document.createElement('div');
    previewDiv.style.color = '#00ff00';
    previewDiv.innerHTML = '$ <span id="user-typed"></span>';

    document.getElementById('chat-messages').appendChild(previewDiv);

    new Typed('#user-typed', {
        strings: [command],
        typeSpeed: 50,
        showCursor: false,
        onComplete: function() {
            // Submit the actual message after typing animation
            submitMessage(command);
        }
    });
}

// Multiple typing animations for system messages
function showSystemMessages() {
    const messages = [
        "Initializing De Onderbuik Terminal...",
        "Loading event database...",
        "Connecting to enrichment pipeline...",
        "System ready."
    ];

    new Typed('#system-status', {
        strings: messages,
        typeSpeed: 40,
        backDelay: 500,
        backSpeed: 0,
        cursorChar: '_',
        onStringTyped: function(arrayPos, self) {
            if (arrayPos === messages.length - 1) {
                // Last message - change cursor to block
                self.cursor.innerHTML = '█';
            }
        }
    });
}

// Simulate terminal loading animation
function showLoadingAnimation(targetId) {
    const frames = ['⠋', '⠙', '⠹', '⠸', '⠼', '⠴', '⠦', '⠧', '⠇', '⠏'];
    let frameIndex = 0;

    const spinner = setInterval(() => {
        document.getElementById(targetId).textContent = frames[frameIndex];
        frameIndex = (frameIndex + 1) % frames.length;
    }, 80);

    return spinner; // Return interval ID to clear later
}

eventSource.addEventListener('done', function(event) {
    eventSource.close();
    // Re-enable input with typing effect
    const inputElement = document.querySelector('input[name="message"]');
    inputElement.disabled = false;

    // Add completion indicator
    const completeDiv = document.createElement('div');
    completeDiv.style.color = '#008800';
    completeDiv.id = 'complete-' + Date.now();
    document.getElementById('chat-messages').appendChild(completeDiv);

    new Typed('#' + completeDiv.id, {
        strings: ["^500[COMPLETE]^1000"],
        typeSpeed: 100,
        showCursor: false
    });
});
</script>
```

**CSS Enhancements for Typed.js with Terminal CSS**:

```css
/* Terminal-specific Typed.js styles */
.typed-cursor {
  color: #00ff00;
  font-weight: normal;
  animation: terminalBlink 1s infinite;
}

@keyframes terminalBlink {
  0%,
  49% {
    opacity: 1;
  }
  50%,
  100% {
    opacity: 0;
  }
}

/* Different cursor styles for different states */
.typed-cursor.typing {
  animation: none;
  opacity: 1;
}

.typed-cursor.waiting {
  color: #ffff00;
  animation: terminalBlink 0.5s infinite;
}

/* Terminal command line effect */
.terminal-typed {
  font-family: "Courier New", Courier, monospace;
  font-size: 14px;
  line-height: 1.4;
}

/* Matrix-style rain effect for loading (optional) */
@keyframes matrix-rain {
  0% {
    transform: translateY(-100%);
  }
  100% {
    transform: translateY(100%);
  }
}

.matrix-loading {
  color: #00ff00;
  animation: matrix-rain 2s linear infinite;
}
```

**Why SSE with Typing Animation**:

- Authentic terminal experience
- Visual feedback during processing
- Simpler than WebSockets
- Auto-reconnection
- Works with HTTP/2

### 4. Interactive Components with Security

**Directive**: Build reusable HTMX-powered components with TUI styling and proper security measures.

**CRITICAL SECURITY DIRECTIVE**: The server MUST sanitize ALL content that could be influenced by user input using a library like Bleach before rendering. NEVER use the `| safe` filter on user-influenced content without proper sanitization on the server side to prevent XSS attacks.

```html
<!-- templates/partials/processing_job.html -->
<div
  class="terminal-window"
  id="job-{{ job_id }}"
  hx-get="/job-status/{{ job_id }}"
  hx-trigger="load, every 2s"
  hx-swap="outerHTML"
>
  <div class="terminal-header">[PROCESSING]</div>
  <pre>
Job ID: {{ job_id }}
Status: PROCESSING
Progress: [{% for i in range(10) %}{% if i < progress // 10 %}■{% else %}□{% endif %}{% endfor %}] {{ progress }}%

> Please wait...
  </pre>
</div>

<!-- templates/partials/upload_result.html -->
<div class="terminal-window" id="upload-result-{{ context_id }}">
  <div class="terminal-header">[EVENT EXTRACTED]</div>
  <pre>
┌─────────────────────────────────────────────────────────┐
│ CONTEXT ANALYSIS COMPLETE                              │
├─────────────────────────────────────────────────────────┤
│ Context: {{ context[:100]|e }}...                      │
│                                                         │
│ METADATA:                                               │
│ ├─ City:       {{ metadata.city|e if metadata.city else 'N/A' }}
│ ├─ Date:       {{ metadata.event_date|e if metadata.event_date else 'N/A' }}
│ ├─ Venue:      {{ metadata.venue_name|e if metadata.venue_name else 'N/A' }}
│ └─ Type:       {{ metadata.event_type|e if metadata.event_type else 'N/A' }}
│                                                         │
│ Processing Time: {{ processing_time }}ms               │
└─────────────────────────────────────────────────────────┘
  </pre>

  <div style="margin-top: 10px;">
    <button
      hx-get="/context/{{ context_id }}/full"
      hx-target="#modal-content"
      hx-trigger="click"
    >
      VIEW FULL
    </button>

    <button
      hx-post="/context/{{ context_id }}/enrich"
      hx-target="#job-{{ context_id }}"
      hx-swap="outerHTML"
    >
      ENRICH
    </button>
  </div>
</div>

<!-- templates/partials/chat_message.html -->
<!-- SECURITY: Server MUST sanitize content with Bleach before rendering -->
<div class="chat-message" style="margin: 10px 0;">
  {% if role == 'user' %}
  <div style="color: #00ff00;">> User: {{ content|e }}</div>
  {% else %}
  <div style="color: #00ffff;" class="assistant-response">
    > Assistant:
    <!-- CRITICAL: content is pre-sanitized on server with Bleach -->
    <!-- Only safe, sanitized HTML is allowed here -->
    <span id="typed-{{ message_id }}">{{ content }}</span>
  </div>

  {% if citations %}
  <div style="color: #008888; margin-left: 20px; font-size: 0.9em;">
    Sources: {% for citation in citations %}
    <button
      hx-get="/source/{{ citation.id }}"
      hx-target="#modal-content"
      style="color: #00ffff; text-decoration: underline;"
    >
      {{ loop.index }}
    </button>
    {% endfor %}
  </div>
  {% endif %} {% endif %}
</div>

<!-- templates/partials/filter_bar.html -->
<div class="terminal-window">
  <div class="terminal-header">[SEARCH FILTERS]</div>

  <form
    hx-get="/search"
    hx-target="#results"
    hx-trigger="change"
    style="display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 10px;"
  >
    <div>
      <label>City:</label>
      <select name="city">
        <option value="">--ALL--</option>
        <option value="Amsterdam">Amsterdam</option>
        <option value="Rotterdam">Rotterdam</option>
        <option value="Utrecht">Utrecht</option>
      </select>
    </div>

    <div>
      <label>From:</label>
      <input type="date" name="date_from" />
    </div>

    <div>
      <label>To:</label>
      <input type="date" name="date_to" />
    </div>

    <div>
      <label>Type:</label>
      <select name="event_type">
        <option value="">--ALL--</option>
        <option value="music">Music</option>
        <option value="art">Art</option>
        <option value="theater">Theater</option>
      </select>
    </div>

    <div>
      <label>Max Price: €<span id="price-display">50</span></label>
      <input
        type="range"
        name="price_max"
        min="0"
        max="100"
        value="50"
        oninput="document.getElementById('price-display').textContent=this.value"
        hx-trigger="change throttle:500ms"
      />
    </div>
  </form>
</div>

<!-- templates/partials/job_error.html -->
<div class="terminal-window" style="border-color: #ff0000;">
  <div class="terminal-header" style="color: #ff0000;">[ERROR]</div>
  <pre style="color: #ff0000;">
╔════════════════════════════════════════════════════════╗
║ ERROR ENCOUNTERED                                      ║
╠════════════════════════════════════════════════════════╣
║ {{ error|e }}                                         ║
╚════════════════════════════════════════════════════════╝
  </pre>
</div>
```

**Why These Components**:

- TUI aesthetic consistency
- Reusable across pages
- Self-contained logic
- Progressive enhancement
- Security-first design

### 5. Typed.js Integration Examples with Terminal CSS

**Directive**: Use Typed.js ([source](https://mattboldt.com/demos/typed-js/)) throughout the interface for authentic terminal typing effects.

```html
<!-- Example: Welcome message on page load -->
<div class="terminal-window">
  <div class="terminal-header">[SYSTEM STATUS]</div>
  <pre id="welcome-message"></pre>
</div>

<script>
  document.addEventListener("DOMContentLoaded", function () {
    // Welcome sequence with Typed.js
    new Typed("#welcome-message", {
      strings: [
        "Booting De Onderbuik Terminal v3.0...^1000\n" +
          "Loading modules:^500\n" +
          "  [OK] Event extraction engine^200\n" +
          "  [OK] Enrichment pipeline^200\n" +
          "  [OK] Conversation graph^200\n" +
          "  [OK] Cache system^200\n" +
          "^500\nSystem ready.^500\n" +
          'Type "help" for available commands.',
      ],
      typeSpeed: 30,
      showCursor: true,
      cursorChar: "▊",
      contentType: "text",
      onComplete: function (self) {
        // Blink cursor for 3 seconds then remove
        setTimeout(() => self.cursor.remove(), 3000);
      },
    });
  });
</script>

<!-- Example: Error messages with typing effect -->
<div id="error-container"></div>

<script>
  function showError(errorMessage) {
    const errorDiv = document.createElement("div");
    errorDiv.className = "terminal-window";
    errorDiv.style.borderColor = "#ff0000";
    errorDiv.innerHTML = `
        <div class="terminal-header" style="color: #ff0000;">[ERROR]</div>
        <pre id="error-${Date.now()}" style="color: #ff0000;"></pre>
    `;
    document.getElementById("error-container").appendChild(errorDiv);

    new Typed(`#error-${Date.now()}`, {
      strings: [`ERROR: ${errorMessage}\n^500Press any key to continue...`],
      typeSpeed: 50,
      showCursor: true,
      cursorChar: "_",
      cursorColor: "#ff0000",
    });
  }
</script>

<!-- Example: Search results with progressive typing -->
<div id="search-results"></div>

<script>
  function displaySearchResults(results) {
    const resultsDiv = document.createElement("div");
    resultsDiv.className = "terminal-window";
    resultsDiv.innerHTML = `
        <div class="terminal-header">[SEARCH RESULTS]</div>
        <pre id="results-${Date.now()}"></pre>
    `;
    document.getElementById("search-results").appendChild(resultsDiv);

    // Format results as terminal table
    let resultStrings = ["Found " + results.length + " events:\n\n"];
    resultStrings.push(
      "┌─────┬──────────────────────┬──────────┬───────────┐\n"
    );
    resultStrings.push(
      "│ ID  │ Event Name           │ Date     │ Location  │\n"
    );
    resultStrings.push(
      "├─────┼──────────────────────┼──────────┼───────────┤\n"
    );

    results.forEach((result, idx) => {
      resultStrings.push(
        `│ ${String(idx + 1).padEnd(3)} │ ${result.name.padEnd(
          20
        )} │ ${result.date.padEnd(8)} │ ${result.location.padEnd(9)} │\n`
      );
    });

    resultStrings.push("└─────┴──────────────────────┴──────────┴───────────┘");

    new Typed(`#results-${Date.now()}`, {
      strings: resultStrings,
      typeSpeed: 10, // Faster for data display
      showCursor: false,
      onComplete: function () {
        // Add interactive prompt after results
        addInteractivePrompt();
      },
    });
  }
</script>

<!-- Example: Form validation feedback -->
<script>
  function showValidationMessage(fieldId, message, isError = false) {
    const msgId = `validation-${Date.now()}`;
    const msgDiv = document.createElement("div");
    msgDiv.id = msgId;
    msgDiv.style.color = isError ? "#ff0000" : "#00ff00";
    msgDiv.style.fontSize = "0.9em";
    msgDiv.style.marginTop = "5px";

    // Insert after the field
    const field = document.getElementById(fieldId);
    field.parentNode.insertBefore(msgDiv, field.nextSibling);

    new Typed("#" + msgId, {
      strings: [`^200${isError ? "✗" : "✓"} ${message}`],
      typeSpeed: 40,
      showCursor: false,
      onComplete: function () {
        if (!isError) {
          // Remove success messages after 3 seconds
          setTimeout(() => msgDiv.remove(), 3000);
        }
      },
    });
  }
</script>
```

**Terminal CSS + Typed.js Best Practices**:

1. **Consistent Cursor Styles**: Use block cursor (`█` or `▊`) for active typing, underscore (`_`) for waiting states
2. **Appropriate Type Speeds**:
   - System messages: 30-40ms
   - User input echo: 50ms
   - Data/tables: 10-20ms
   - Errors: 50ms (to grab attention)
3. **Smart Delays**: Use `^1000` notation for pauses in multi-line outputs
4. **Cleanup**: Always remove cursors after completion or provide timeout
5. **Monospace Alignment**: Ensure typed content maintains terminal grid alignment

### 6. Modal & Toast System with TUI Style

**Directive**: Implement lightweight modals and toasts with terminal aesthetics and typing effects.

```html
<!-- Modal system -->
<div
  id="modal"
  style="display: none; position: fixed; inset: 0; z-index: 50; background: rgba(0,0,0,0.9);"
  onclick="if(event.target === this) this.style.display='none'"
>
  <div
    style="display: flex; align-items: center; justify-content: center; min-height: 100vh; padding: 20px;"
  >
    <div
      class="terminal-window"
      style="max-width: 800px; width: 100%; max-height: 80vh; overflow: auto;"
    >
      <div class="terminal-header">
        [DETAIL VIEW]
        <button
          onclick="document.getElementById('modal').style.display='none'"
          style="float: right; border: none;"
        >
          X
        </button>
      </div>

      <div id="modal-content" style="padding: 10px;">
        <!-- Content will be swapped here -->
      </div>
    </div>
  </div>
</div>

<!-- Toast notifications -->
<template id="toast-template">
  <div
    class="terminal-window"
    style="margin-bottom: 10px; border-color: #ffff00; animation: fadeIn 0.3s;"
    onload="setTimeout(() => this.remove(), 5000)"
  >
    <div style="color: #ffff00;">
      [NOTIFICATION] <span class="toast-message"></span>
    </div>
  </div>
</template>

<style>
  @keyframes fadeIn {
    from {
      opacity: 0;
      transform: translateY(20px);
    }
    to {
      opacity: 1;
      transform: translateY(0);
    }
  }
</style>
```

**Why This Approach**:

- Consistent TUI aesthetic
- No external dependencies
- Lightweight and fast
- Accessible patterns

### 6. Progressive Enhancement

**Directive**: Ensure the app works without JavaScript, then enhance with HTMX.

```python
# Progressive enhancement:
class ProgressiveEnhancement:
    @app.get("/events")
    async def events_page(request: Request,
                         page: int = 1,
                         htmx: bool = Depends(is_htmx_request)):
        """Events page with progressive enhancement."""

        events = await get_events(page=page)

        # Sanitize all event data
        for event in events:
            event.title = bleach.clean(event.title, strip=True)
            event.description = bleach.clean(event.description, strip=True)

        if htmx:
            # Return partial for HTMX request
            return templates.TemplateResponse("partials/event_list.html", {
                "request": request,
                "events": events
            })
        else:
            # Return full page for regular request
            return templates.TemplateResponse("events.html", {
                "request": request,
                "events": events,
                "page": page
            })

    def is_htmx_request(request: Request) -> bool:
        """Check if request is from HTMX."""
        return request.headers.get("HX-Request") == "true"

    @app.middleware("http")
    async def add_htmx_headers(request: Request, call_next):
        """Add HTMX-specific headers."""

        response = await call_next(request)

        # Trigger events on client
        if hasattr(response, "headers"):
            # Trigger page title update
            if new_title := request.state.get("page_title"):
                response.headers["HX-Trigger"] = json.dumps({
                    "updateTitle": new_title
                })

        return response
```

**Why Progressive Enhancement**:

- Works for all users
- Better SEO
- Faster initial load
- Graceful degradation

## Repository Structure for Phase 7

```
de_onderbuik_v3/
│
├── interfaces/
│   └── web/                    # [EXTEND]
│       ├── templates/          # [EXTEND]
│       │   ├── base.html      # [CREATE] Base template with TUI
│       │   ├── index.html     # [CREATE] Home page with TUI
│       │   ├── chat.html      # [CREATE] Chat interface with TUI
│       │   ├── events.html    # [CREATE] Events listing with TUI
│       │   └── partials/      # [CREATE] HTMX partials with TUI
│       │       ├── processing_job.html
│       │       ├── upload_result.html
│       │       ├── chat_message.html
│       │       ├── event_card.html
│       │       ├── filter_bar.html
│       │       ├── job_error.html
│       │       └── modal_content.html
│       ├── static/             # [EXTEND]
│       │   ├── css/
│       │   │   ├── terminal.css # [CREATE] Terminal CSS (self-hosted)
│       │   │   └── custom.css  # [CREATE] Custom TUI styles
│       │   ├── js/
│       │   │   ├── typed.min.js # [CREATE] Typed.js v2.1.0 (self-hosted from https://mattboldt.com/demos/typed-js/)
│       │   │   ├── htmx.min.js  # [CREATE] HTMX (self-hosted)
│       │   │   └── app.js      # [CREATE] Minimal JS helpers + Typed.js configs
│       │   └── fonts/          # [CREATE] Monospace fonts
│       ├── components/         # [CREATE] UI components
│       │   ├── __init__.py
│       │   ├── forms.py       # Form handling
│       │   ├── filters.py     # Template filters
│       │   ├── sanitizers.py  # [CREATE] HTML sanitization
│       │   └── helpers.py     # UI helpers
│       └── security/           # [CREATE] Security utilities
│           ├── __init__.py
│           └── content_sanitizer.py # Bleach integration
│
├── api/                        # [EXTEND]
│   └── routes/
│       ├── ui.py              # [CREATE] UI endpoints
│       ├── htmx.py            # [CREATE] HTMX endpoints
│       ├── sse.py             # [CREATE] SSE streaming
│       └── jobs.py            # [CREATE] Async job handling
│
├── core/
│   └── jobs/                   # [CREATE] Job management
│       ├── __init__.py
│       ├── manager.py         # Job queue manager
│       └── storage.py         # Job storage (Redis adapter)
│
├── tests/
│   ├── ui/                    # [CREATE] UI tests
│   │   ├── test_templates.py
│   │   ├── test_htmx.py
│   │   ├── test_sse.py
│   │   ├── test_jobs.py
│   │   └── test_security.py  # [CREATE] Security tests
│   └── e2e/                   # [CREATE] E2E tests
│       └── test_user_flow.py
│
└── scripts/
    └── test_ui.py             # [CREATE] UI testing script
```

### File Creation Priority

1. **First Priority (Core UI & Security)**:

   - `interfaces/web/security/content_sanitizer.py` - Bleach integration
   - `interfaces/web/templates/base.html` - Base template with TUI
   - `interfaces/web/templates/index.html` - Home page
   - `api/routes/ui.py` - UI endpoints
   - `api/routes/htmx.py` - HTMX handlers
   - `api/routes/jobs.py` - Async job handling

2. **Second Priority (Interactivity)**:

   - `interfaces/web/templates/partials/*` - HTMX partials
   - `api/routes/sse.py` - Streaming endpoints
   - `interfaces/web/components/forms.py` - Form handling
   - `core/jobs/manager.py` - Job queue management

3. **Third Priority (Enhancement)**:
   - `interfaces/web/static/css/custom.css` - TUI styling
   - `interfaces/web/static/js/app.js` - Typing effects
   - `tests/ui/test_security.py` - Security tests
   - `tests/e2e/test_user_flow.py` - E2E tests

## Implementation Checklist

1. **Security Setup**

   - [ ] Install and configure Bleach
   - [ ] Create content sanitization module
   - [ ] Implement sanitization middleware
   - [ ] Add security tests

2. **Template Setup**

   - [ ] Configure Jinja2
   - [ ] Create TUI base template
   - [ ] Set up partials system
   - [ ] Add template filters
   - [ ] Ensure monospace fonts throughout

3. **Async Job System**

   - [ ] Implement job manager
   - [ ] Create job storage (Redis)
   - [ ] Build polling endpoints
   - [ ] Add progress tracking

4. **HTMX Integration**

   - [ ] Self-host HTMX library
   - [ ] Create HTMX endpoints
   - [ ] Implement swapping strategies
   - [ ] Add loading indicators with TUI style

5. **Typed.js Integration**

   - [ ] Install/self-host Typed.js (from https://mattboldt.com/demos/typed-js/)
   - [ ] Configure terminal-style cursors (block/underscore)
   - [ ] Set appropriate typing speeds for different contexts
   - [ ] Implement welcome/boot sequence animation
   - [ ] Add typing effects to chat messages
   - [ ] Create error message animations
   - [ ] Test with Terminal CSS for visual consistency

6. **SSE Streaming**

   - [ ] Implement SSE endpoint with proper initiation
   - [ ] Add client-side handling
   - [ ] Integrate Typed.js for streaming text
   - [ ] Create fallback for older browsers
   - [ ] Test streaming performance

7. **Interactive Components**

   - [ ] Upload component with async processing
   - [ ] Chat interface with Typed.js animation
   - [ ] Search filters with TUI style
   - [ ] Modal system with terminal aesthetic
   - [ ] Form validation with typing feedback

## Testing Requirements

```python
# Test scenarios:
- Page loads without JavaScript
- HTMX requests return correct partials
- SSE streaming works smoothly with proper initiation
- Typed.js animations render correctly with Terminal CSS
- Typing speed configurations work as expected
- Cursor styles (block/underscore) display properly
- Multi-line typing with delays (^1000 notation) works
- Typed.js cleanup (cursor removal) functions properly
- Forms submit correctly
- Long-running tasks don't timeout
- Job polling works reliably
- Modal and toasts display properly with typing effects
- Mobile responsive design maintains monospace alignment
- Accessibility standards met with typing animations
- XSS prevention works (security tests)
- Content sanitization is applied correctly
- SRI hashes are validated for Typed.js CDN
- Terminal CSS and Typed.js work together seamlessly
```

## Security Requirements

1. **Content Sanitization**

   - ALL user-influenced content MUST be sanitized with Bleach
   - NEVER use `| safe` filter on unsanitized content
   - Whitelist allowed HTML tags explicitly
   - Strip all JavaScript and event handlers

2. **Asset Security**

   - Self-host all CSS and JavaScript in production
   - OR use SRI integrity hashes for CDN resources
   - Verify integrity hashes on deployment

3. **Session Security**
   - Use secure session tokens
   - Implement CSRF protection
   - Set appropriate security headers

## Common Pitfalls to Avoid

1. **Don't trust user input** - Always sanitize with Bleach
2. **Don't skip SRI hashes** - Security risk in production
3. **Don't block on long tasks** - Use async job pattern
4. **Don't require JavaScript** - Everything should work without it
5. **Don't over-engineer** - Keep it simple with HTMX
6. **Don't ignore accessibility** - Use semantic HTML
7. **Don't skip loading states** - Show progress indicators
8. **Don't forget mobile** - Test on small screens
9. **Don't mix fonts** - Maintain monospace throughout

## Success Criteria

- ✅ TUI aesthetic with monospace fonts throughout
- ✅ Terminal CSS integrated seamlessly
- ✅ Typed.js animations work across all components
- ✅ Authentic terminal typing experience (30-50ms speeds)
- ✅ Works without JavaScript enabled (progressive enhancement)
- ✅ HTMX enhances all interactions
- ✅ SSE streaming with Typed.js animation
- ✅ Async job handling prevents timeouts
- ✅ All content properly sanitized with Bleach
- ✅ Page load time < 1 second
- ✅ Mobile responsive design with monospace alignment
- ✅ Accessibility score > 90
- ✅ No build step required
- ✅ Zero XSS vulnerabilities
- ✅ All external assets (Typed.js, Terminal CSS) secured with SRI hashes

## Next Phase Dependencies

Phase 8 will require:

- Working web interface with TUI aesthetic
- All endpoints implemented with security
- Templates finalized with proper sanitization
- Static assets optimized and secured
- Async job system operational

Ensure UI is fully functional and secure before proceeding to deployment.
