# Web Interface Fix: From Disaster to Architecture — Implementation Guide

## Objective

Transform the current 894-line template monstrosity into a maintainable, performant web application that properly leverages HTMX, implements real component architecture, and follows modern web development best practices while maintaining the TUI aesthetic.

## Critical Decisions & Rationale

### 1. Template Decomposition: Maximum 100 Lines Per File

**Directive**: Break the monolithic template into focused, composable pieces with clear responsibilities.

```python
# Template structure requirements:
"""
templates/
├── base.html                 # 50 lines max - layout only
├── pages/
│   ├── index.html           # 80 lines max - page structure
│   ├── chat.html            # 60 lines max
│   └── events.html          # 60 lines max
├── components/              # Reusable HTMX components
│   ├── chat_message.html    # 30 lines - single message
│   ├── log_entry.html       # 20 lines - single log
│   ├── event_card.html      # 40 lines - event display
│   └── upload_form.html     # 50 lines - upload UI
└── partials/               # HTMX response fragments
    ├── chat_stream.html     # 15 lines - SSE container
    ├── log_stream.html      # 15 lines - log container
    └── job_status.html      # 20 lines - status update
"""

# Base template with proper separation:
<!-- templates/base.html -->
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{% block title %}De Onderbuik{% endblock %}</title>

    <!-- Single CSS entry point -->
    <link rel="stylesheet" href="{{ url_for('static', path='/css/main.css') }}">

    <!-- HTMX core only -->
    <script src="{{ url_for('static', path='/js/vendor/htmx.min.js') }}"></script>

    {% block head %}{% endblock %}
</head>
<body>
    <div id="app" class="terminal-container">
        {% block content %}{% endblock %}
    </div>

    <!-- Single JS entry point -->
    <script type="module" src="{{ url_for('static', path='/js/app.js') }}"></script>
    {% block scripts %}{% endblock %}
</body>
</html>
```

**Why This Approach**:

- Each template has a single responsibility
- Easy to locate and modify specific functionality
- Enables true component reusability
- Simplifies testing and maintenance

**Alternatives Considered**:

- React/Vue components: Overkill for HTMX architecture
- Web Components: Limited server-side rendering
- PHP-style includes: No component encapsulation

**Recommendation**: Strict template size limits with automatic CI checks.

### 2. JavaScript Modularization: ES6 Modules with Clear Boundaries

**Directive**: Extract all JavaScript into focused ES6 modules with explicit exports and no global state.

```javascript
// static/js/modules/state.js - Centralized state management
export class AppState {
  constructor() {
    this.#state = {
      ui: {
        panels: { logs: { collapsed: false, width: 400 } },
        theme: "dark",
        autoScroll: true,
      },
      chat: {
        messages: [],
        streaming: false,
        sessionId: null,
      },
      logs: {
        entries: [],
        lastTimestamp: null,
        filters: { level: "all", logger: null },
      },
      metrics: {
        totalCost: 0,
        requestCount: 0,
        errorRate: 0,
      },
    };

    this.#subscribers = new Map();
    this.#persistence = new StatePeristence();
  }

  // Private state - no direct access
  #state;
  #subscribers;
  #persistence;

  // Getters with immutable returns
  get(path) {
    const keys = path.split(".");
    let value = this.#state;
    for (const key of keys) {
      value = value?.[key];
    }
    return structuredClone(value); // Deep clone to prevent mutations
  }

  // Controlled mutations with validation
  set(path, value, options = {}) {
    const keys = path.split(".");
    const lastKey = keys.pop();
    let target = this.#state;

    for (const key of keys) {
      target = target[key] ??= {};
    }

    const oldValue = target[lastKey];
    target[lastKey] = value;

    // Notify subscribers
    this.#notifySubscribers(path, value, oldValue);

    // Persist if needed
    if (options.persist) {
      this.#persistence.save(path, value);
    }

    return value;
  }

  // Subscribe to state changes
  subscribe(path, callback) {
    if (!this.#subscribers.has(path)) {
      this.#subscribers.set(path, new Set());
    }
    this.#subscribers.get(path).add(callback);

    // Return unsubscribe function
    return () => this.#subscribers.get(path)?.delete(callback);
  }

  #notifySubscribers(path, newValue, oldValue) {
    // Notify exact path subscribers
    this.#subscribers.get(path)?.forEach((cb) => cb(newValue, oldValue));

    // Notify parent path subscribers
    const parts = path.split(".");
    while (parts.length > 1) {
      parts.pop();
      const parentPath = parts.join(".");
      this.#subscribers
        .get(parentPath)
        ?.forEach((cb) => cb(this.get(parentPath), null));
    }
  }
}

// static/js/modules/stream.js - Unified SSE handling
export class StreamManager {
  constructor(state) {
    this.state = state;
    this.connections = new Map();
    this.reconnectAttempts = new Map();
  }

  connect(endpoint, handlers) {
    // Only one connection per endpoint
    if (this.connections.has(endpoint)) {
      return this.connections.get(endpoint);
    }

    const eventSource = new EventSource(endpoint);

    // Unified error handling with exponential backoff
    eventSource.onerror = (error) => {
      const attempts = this.reconnectAttempts.get(endpoint) || 0;

      if (attempts < 5) {
        const delay = Math.min(1000 * Math.pow(2, attempts), 30000);
        console.log(`Reconnecting to ${endpoint} in ${delay}ms...`);

        setTimeout(() => {
          this.reconnectAttempts.set(endpoint, attempts + 1);
          this.connect(endpoint, handlers);
        }, delay);
      } else {
        handlers.onMaxRetriesReached?.();
      }
    };

    // Reset attempts on successful connection
    eventSource.onopen = () => {
      this.reconnectAttempts.set(endpoint, 0);
      handlers.onConnect?.();
    };

    // Register message handlers
    Object.entries(handlers).forEach(([event, handler]) => {
      if (!event.startsWith("on")) {
        eventSource.addEventListener(event, handler);
      }
    });

    this.connections.set(endpoint, eventSource);
    return eventSource;
  }

  disconnect(endpoint) {
    const connection = this.connections.get(endpoint);
    if (connection) {
      connection.close();
      this.connections.delete(endpoint);
      this.reconnectAttempts.delete(endpoint);
    }
  }

  disconnectAll() {
    this.connections.forEach((conn) => conn.close());
    this.connections.clear();
    this.reconnectAttempts.clear();
  }
}

// static/js/app.js - Main application entry point
import { AppState } from "./modules/state.js";
import { StreamManager } from "./modules/stream.js";
import { ChatController } from "./modules/chat.js";
import { LogController } from "./modules/logs.js";
import { ResizeController } from "./modules/resize.js";
import { HTMXConfig } from "./modules/htmx-config.js";

class Application {
  constructor() {
    // Single source of truth for state
    this.state = new AppState();

    // Initialize controllers
    this.stream = new StreamManager(this.state);
    this.chat = new ChatController(this.state, this.stream);
    this.logs = new LogController(this.state, this.stream);
    this.resize = new ResizeController(this.state);

    // Configure HTMX properly
    this.htmxConfig = new HTMXConfig(this.state);

    // Initialize on DOM ready
    if (document.readyState !== "loading") {
      this.init();
    } else {
      document.addEventListener("DOMContentLoaded", () => this.init());
    }
  }

  init() {
    // Set up HTMX event handlers properly
    this.htmxConfig.setup();

    // Initialize controllers
    this.chat.init();
    this.logs.init();
    this.resize.init();

    // Connect streams
    this.connectStreams();

    // Restore state from storage
    this.state.restore();
  }

  connectStreams() {
    // Single SSE connection for logs
    this.stream.connect("/api/logs/stream", {
      log: (event) => this.logs.handleLogEvent(event),
      onConnect: () => console.log("Log stream connected"),
      onMaxRetriesReached: () => this.logs.showConnectionError(),
    });
  }
}

// Single application instance - no globals
const app = new Application();

// Export for debugging only in development
if (import.meta.env.DEV) {
  window.__app = app;
}
```

**Why ES6 Modules**:

- Clear dependency graph
- No global namespace pollution
- Tree-shaking capability
- Better IDE support

### 3. HTMX-First Interactions: Embrace the Library

**Directive**: Use HTMX as intended - let it handle DOM updates, not fight against it with manual JavaScript.

```html
<!-- components/chat_message.html - Let HTMX do the work -->
<div
  class="chat-message"
  hx-get="/api/chat/actions/{{ message.id }}"
  hx-trigger="revealed"
  hx-swap="afterend"
>
  <div class="message-header">
    <span class="message-role">{{ message.role }}</span>
    <span class="message-time">{{ message.timestamp }}</span>
  </div>

  <div
    class="message-content"
    hx-ext="sse"
    {%
    if
    message.streaming
    %}
    sse-connect="/api/chat/stream/{{ message.id }}"
    sse-swap="content"
    {%
    endif
    %}
  >
    {{ message.content }}
  </div>

  <!-- Let HTMX handle actions -->
  <div class="message-actions" hx-boost="true">
    <button
      hx-post="/api/chat/copy/{{ message.id }}"
      hx-swap="none"
      hx-on::after-request="if(event.detail.successful) this.textContent='Copied!'"
    >
      Copy
    </button>
    <button
      hx-post="/api/chat/retry/{{ message.id }}"
      hx-target="#chat-messages"
      hx-swap="beforeend"
    >
      Retry
    </button>
  </div>
</div>

<!-- static/js/modules/htmx-config.js - Configure, don't fight -->
export class HTMXConfig { constructor(state) { this.state = state; } setup() {
// Configure HTMX properly htmx.config.historyCacheSize = 10;
htmx.config.defaultSwapStyle = 'innerHTML'; htmx.config.defaultSwapDelay = 0;
htmx.config.defaultSettleDelay = 20; htmx.config.includeIndicatorStyles = false;
// We'll use CSS // Add request headers
document.body.addEventListener('htmx:configRequest', (event) => {
event.detail.headers['X-Request-ID'] = crypto.randomUUID(); // Add CSRF token if
needed const token = this.state.get('security.csrfToken'); if (token) {
event.detail.headers['X-CSRF-Token'] = token; } }); // Handle responses properly
document.body.addEventListener('htmx:afterRequest', (event) => { if
(event.detail.successful) { this.state.set('metrics.requestCount',
this.state.get('metrics.requestCount') + 1 ); } else {
this.handleError(event.detail); } }); // Let HTMX handle history
document.body.addEventListener('htmx:pushedIntoHistory', (event) => {
this.state.set('navigation.currentPath', event.detail.path); }); }
handleError(detail) { // Proper error handling const error = { status:
detail.xhr?.status, message: detail.xhr?.statusText, response:
detail.xhr?.responseText }; // Update state this.state.set('errors.last',
error); // Show user-friendly error this.showErrorToast(error); } }
```

**Why Embrace HTMX**:

- Reduces JavaScript complexity by 80%
- Server-driven UI updates
- Progressive enhancement built-in
- Better accessibility

### 4. Font Loading: One Method, Properly Secured

**Directive**: Use self-hosted fonts with proper @font-face declarations. No fake security theater.

```css
/* static/css/fonts.css - Single source of truth for fonts */
@font-face {
  font-family: "Berkeley Mono";
  src: url("/static/fonts/BerkeleyMono-Regular.woff2") format("woff2"), url("/static/fonts/BerkeleyMono-Regular.woff")
      format("woff");
  font-weight: 400;
  font-style: normal;
  font-display: swap; /* Prevent FOIT */
}

@font-face {
  font-family: "Berkeley Mono";
  src: url("/static/fonts/BerkeleyMono-Bold.woff2") format("woff2"), url("/static/fonts/BerkeleyMono-Bold.woff")
      format("woff");
  font-weight: 700;
  font-style: normal;
  font-display: swap;
}

/* Fallback stack */
:root {
  --font-mono: "Berkeley Mono", "SF Mono", "Monaco", "Inconsolata", "Fira Code",
    "Fira Mono", "Droid Sans Mono", "Courier New", monospace;
}
```

```python
# api/static_files.py - Proper static file serving
from fastapi import Response
from fastapi.responses import FileResponse
import hashlib
from pathlib import Path

class StaticFileHandler:
    def __init__(self):
        self.static_dir = Path("static")
        self.font_dir = self.static_dir / "fonts"
        self.cache_headers = {
            "Cache-Control": "public, max-age=31536000, immutable",
            "X-Content-Type-Options": "nosniff"
        }

    async def serve_font(self, filename: str) -> Response:
        """Serve font files with proper caching."""

        file_path = self.font_dir / filename

        # Security: Prevent directory traversal
        if not file_path.resolve().is_relative_to(self.font_dir):
            raise HTTPException(404, "Font not found")

        if not file_path.exists():
            raise HTTPException(404, "Font not found")

        # Generate ETag for caching
        with open(file_path, 'rb') as f:
            content = f.read()
            etag = hashlib.md5(content).hexdigest()

        return FileResponse(
            file_path,
            media_type="font/woff2" if filename.endswith('.woff2') else "font/woff",
            headers={
                **self.cache_headers,
                "ETag": f'"{etag}"'
            }
        )
```

**Why Self-Hosted**:

- No external dependencies
- Consistent loading
- Better performance
- Actual security (not referer checking)

### 5. CSS Architecture: Design Tokens & Utility Classes

**Directive**: Implement proper CSS architecture with design tokens, utility classes, and component styles.

```css
/* static/css/design-tokens.css - Single source of truth */
:root {
  /* Colors */
  --color-primary: #00ff00;
  --color-primary-dark: #00cc00;
  --color-secondary: #00ffff;
  --color-error: #ff0000;
  --color-warning: #ffff00;
  --color-bg: #0a0a0a;
  --color-bg-elevated: #1a1a1a;
  --color-text: #00ff00;
  --color-text-dim: #008800;

  /* Spacing */
  --spacing-xs: 0.25rem;
  --spacing-sm: 0.5rem;
  --spacing-md: 1rem;
  --spacing-lg: 1.5rem;
  --spacing-xl: 2rem;
  --spacing-2xl: 3rem;

  /* Typography */
  --font-size-xs: 0.75rem;
  --font-size-sm: 0.875rem;
  --font-size-base: 1rem;
  --font-size-lg: 1.125rem;
  --font-size-xl: 1.25rem;

  /* Layout */
  --container-max: 1200px;
  --sidebar-width: 400px;
  --header-height: 60px;

  /* Animation */
  --transition-fast: 150ms ease;
  --transition-base: 250ms ease;
  --transition-slow: 350ms ease;

  /* Z-index */
  --z-base: 0;
  --z-dropdown: 100;
  --z-sticky: 200;
  --z-overlay: 300;
  --z-modal: 400;
  --z-toast: 500;
}

/* static/css/utilities.css - Utility classes */
/* Spacing */
.p-xs {
  padding: var(--spacing-xs);
}
.p-sm {
  padding: var(--spacing-sm);
}
.p-md {
  padding: var(--spacing-md);
}
.p-lg {
  padding: var(--spacing-lg);
}

.m-xs {
  margin: var(--spacing-xs);
}
.m-sm {
  margin: var(--spacing-sm);
}
.m-md {
  margin: var(--spacing-md);
}
.m-lg {
  margin: var(--spacing-lg);
}

/* Flexbox */
.flex {
  display: flex;
}
.flex-col {
  flex-direction: column;
}
.flex-1 {
  flex: 1;
}
.items-center {
  align-items: center;
}
.justify-between {
  justify-content: space-between;
}

/* Text */
.text-xs {
  font-size: var(--font-size-xs);
}
.text-sm {
  font-size: var(--font-size-sm);
}
.text-base {
  font-size: var(--font-size-base);
}
.text-lg {
  font-size: var(--font-size-lg);
}

.text-dim {
  color: var(--color-text-dim);
}
.text-error {
  color: var(--color-error);
}
.text-warning {
  color: var(--color-warning);
}

/* static/css/components.css - Component styles */
.terminal-window {
  border: 2px solid var(--color-primary);
  background: var(--color-bg);
  padding: var(--spacing-md);
  margin: var(--spacing-md) 0;
}

.terminal-header {
  color: var(--color-primary);
  border-bottom: 1px solid var(--color-primary);
  padding-bottom: var(--spacing-sm);
  margin-bottom: var(--spacing-md);
  font-size: var(--font-size-sm);
  text-transform: uppercase;
}

/* Button component with variants */
.btn {
  padding: var(--spacing-xs) var(--spacing-md);
  border: 1px solid var(--color-primary);
  background: transparent;
  color: var(--color-primary);
  font-family: var(--font-mono);
  font-size: var(--font-size-sm);
  cursor: pointer;
  transition: all var(--transition-fast);
}

.btn:hover {
  background: var(--color-primary);
  color: var(--color-bg);
}

.btn--secondary {
  border-color: var(--color-secondary);
  color: var(--color-secondary);
}

.btn--secondary:hover {
  background: var(--color-secondary);
  color: var(--color-bg);
}

/* No more !important */
```

**Why Design Tokens**:

- Single source of truth
- Consistent spacing and colors
- Easy theme switching
- No magic numbers

### 6. Performance: Virtual Scrolling & Efficient Rendering

**Directive**: Implement virtual scrolling for logs and efficient DOM management.

```javascript
// static/js/modules/virtual-scroll.js - Efficient rendering
export class VirtualScroller {
  constructor(container, options = {}) {
    this.container = container;
    this.itemHeight = options.itemHeight || 30;
    this.bufferSize = options.bufferSize || 5;
    this.items = [];
    this.visibleRange = { start: 0, end: 0 };

    this.setupDOM();
    this.attachListeners();
  }

  setupDOM() {
    // Create virtual scroll structure
    this.wrapper = document.createElement("div");
    this.wrapper.className = "virtual-scroll-wrapper";
    this.wrapper.style.position = "relative";

    this.viewport = document.createElement("div");
    this.viewport.className = "virtual-scroll-viewport";
    this.viewport.style.overflow = "auto";
    this.viewport.style.height = "100%";

    this.spacer = document.createElement("div");
    this.spacer.className = "virtual-scroll-spacer";

    this.content = document.createElement("div");
    this.content.className = "virtual-scroll-content";
    this.content.style.position = "absolute";
    this.content.style.top = "0";
    this.content.style.left = "0";
    this.content.style.right = "0";

    this.viewport.appendChild(this.spacer);
    this.viewport.appendChild(this.content);
    this.wrapper.appendChild(this.viewport);
    this.container.appendChild(this.wrapper);
  }

  attachListeners() {
    let scrollTimeout;
    this.viewport.addEventListener("scroll", () => {
      clearTimeout(scrollTimeout);
      scrollTimeout = setTimeout(() => this.handleScroll(), 10);
    });
  }

  handleScroll() {
    const scrollTop = this.viewport.scrollTop;
    const viewportHeight = this.viewport.clientHeight;

    const startIndex = Math.max(
      0,
      Math.floor(scrollTop / this.itemHeight) - this.bufferSize
    );
    const endIndex = Math.min(
      this.items.length - 1,
      Math.ceil((scrollTop + viewportHeight) / this.itemHeight) +
        this.bufferSize
    );

    if (
      startIndex !== this.visibleRange.start ||
      endIndex !== this.visibleRange.end
    ) {
      this.visibleRange = { start: startIndex, end: endIndex };
      this.render();
    }
  }

  render() {
    const fragment = document.createDocumentFragment();

    for (let i = this.visibleRange.start; i <= this.visibleRange.end; i++) {
      const item = this.items[i];
      if (!item) continue;

      const element = this.renderItem(item, i);
      element.style.position = "absolute";
      element.style.top = `${i * this.itemHeight}px`;
      element.style.height = `${this.itemHeight}px`;
      fragment.appendChild(element);
    }

    this.content.innerHTML = "";
    this.content.appendChild(fragment);

    // Update spacer height
    this.spacer.style.height = `${this.items.length * this.itemHeight}px`;
  }

  renderItem(item, index) {
    // Override in subclass
    const div = document.createElement("div");
    div.textContent = item.toString();
    return div;
  }

  addItems(newItems) {
    const wasAtBottom = this.isAtBottom();
    this.items.push(...newItems);

    this.handleScroll();

    if (wasAtBottom) {
      this.scrollToBottom();
    }
  }

  isAtBottom() {
    const { scrollTop, scrollHeight, clientHeight } = this.viewport;
    return scrollHeight - scrollTop - clientHeight < 50;
  }

  scrollToBottom() {
    this.viewport.scrollTop = this.viewport.scrollHeight;
  }
}

// static/js/modules/logs.js - Log-specific virtual scroller
export class LogScroller extends VirtualScroller {
  renderItem(log, index) {
    const element = document.createElement("div");
    element.className = `log-entry log-level-${log.level}`;
    element.innerHTML = `
            <span class="log-timestamp">${log.timestamp}</span>
            <span class="log-level">${log.level}</span>
            <span class="log-message">${this.escapeHtml(log.message)}</span>
        `;
    return element;
  }

  escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML;
  }
}
```

**Why Virtual Scrolling**:

- Handles thousands of logs efficiently
- Constant memory usage
- Smooth scrolling performance
- No DOM explosion

### 7. Security: Proper XSS Prevention

**Directive**: Implement proper security measures for web context, not terminal context.

```python
# api/security/content_sanitizer.py - Web-appropriate sanitization
from markupsafe import Markup, escape
import bleach

class WebContentSanitizer:
    """Proper XSS prevention for web content."""

    ALLOWED_TAGS = [
        'p', 'br', 'span', 'div',
        'strong', 'em', 'code', 'pre',
        'ul', 'ol', 'li',
        'a', 'img'
    ]

    ALLOWED_ATTRIBUTES = {
        'a': ['href', 'title', 'target'],
        'img': ['src', 'alt', 'width', 'height'],
        'code': ['class'],
        'span': ['class'],
        'div': ['class']
    }

    ALLOWED_PROTOCOLS = ['http', 'https', 'mailto']

    @classmethod
    def sanitize_user_content(cls, content: str) -> str:
        """Sanitize user-generated content for safe display."""

        if not content:
            return ""

        # Clean with bleach
        cleaned = bleach.clean(
            content,
            tags=cls.ALLOWED_TAGS,
            attributes=cls.ALLOWED_ATTRIBUTES,
            protocols=cls.ALLOWED_PROTOCOLS,
            strip=True
        )

        # Additional cleaning for specific patterns
        cleaned = cls._remove_javascript_urls(cleaned)
        cleaned = cls._remove_data_urls(cleaned)

        return cleaned

    @classmethod
    def escape_for_attribute(cls, value: str) -> str:
        """Escape for HTML attributes."""
        return escape(value)

    @classmethod
    def sanitize_json_response(cls, data: dict) -> dict:
        """Recursively sanitize JSON responses."""

        def clean_value(value):
            if isinstance(value, str):
                return cls.sanitize_user_content(value)
            elif isinstance(value, dict):
                return {k: clean_value(v) for k, v in value.items()}
            elif isinstance(value, list):
                return [clean_value(item) for item in value]
            return value

        return clean_value(data)

    @staticmethod
    def _remove_javascript_urls(content: str) -> str:
        """Remove javascript: protocol URLs."""
        import re
        return re.sub(r'javascript:', '', content, flags=re.IGNORECASE)

    @staticmethod
    def _remove_data_urls(content: str) -> str:
        """Remove data: URLs except images."""
        import re
        # Keep data:image URLs but remove others
        return re.sub(r'data:(?!image)[^;]+;[^"\']*', '', content)

# Template usage with proper escaping
from fastapi.templating import Jinja2Templates
from markupsafe import Markup

templates = Jinja2Templates(directory="templates")

# Configure Jinja2 for security
templates.env.autoescape = True  # Always escape by default

# Custom filters for controlled unescaping
@templates.env.filter
def safe_markdown(text):
    """Render markdown safely."""
    import markdown
    html = markdown.markdown(text, extensions=['fenced_code'])
    return Markup(WebContentSanitizer.sanitize_user_content(html))
```

**Why Proper Sanitization**:

- Prevents XSS attacks
- Allows safe rich content
- No terminal-specific sanitization in web context
- Maintains security without breaking functionality

### 8. Error Handling: Resilient & User-Friendly

**Directive**: Implement comprehensive error handling with recovery strategies.

```javascript
// static/js/modules/error-handler.js
export class ErrorHandler {
  constructor(state) {
    this.state = state;
    this.retryQueues = new Map();
    this.errorHistory = [];
    this.maxHistorySize = 50;
  }

  async handle(error, context = {}) {
    // Categorize error
    const errorType = this.categorizeError(error);
    const errorId = crypto.randomUUID();

    const errorRecord = {
      id: errorId,
      type: errorType,
      message: error.message || "Unknown error",
      context,
      timestamp: new Date().toISOString(),
      stackTrace: error.stack,
    };

    // Add to history
    this.errorHistory.unshift(errorRecord);
    if (this.errorHistory.length > this.maxHistorySize) {
      this.errorHistory.pop();
    }

    // Handle based on type
    switch (errorType) {
      case "NETWORK_ERROR":
        return this.handleNetworkError(errorRecord);
      case "RATE_LIMIT":
        return this.handleRateLimit(errorRecord);
      case "AUTH_ERROR":
        return this.handleAuthError(errorRecord);
      case "VALIDATION_ERROR":
        return this.handleValidationError(errorRecord);
      default:
        return this.handleGenericError(errorRecord);
    }
  }

  categorizeError(error) {
    if (error.code === "ECONNREFUSED" || error.message?.includes("fetch")) {
      return "NETWORK_ERROR";
    }
    if (error.status === 429 || error.message?.includes("rate limit")) {
      return "RATE_LIMIT";
    }
    if (error.status === 401 || error.status === 403) {
      return "AUTH_ERROR";
    }
    if (error.status === 400 || error.message?.includes("validation")) {
      return "VALIDATION_ERROR";
    }
    return "GENERIC_ERROR";
  }

  async handleNetworkError(error) {
    // Exponential backoff retry
    const retryKey = `${error.context.endpoint || "unknown"}`;

    if (!this.retryQueues.has(retryKey)) {
      this.retryQueues.set(retryKey, {
        attempts: 0,
        nextRetry: Date.now(),
      });
    }

    const queue = this.retryQueues.get(retryKey);

    if (queue.attempts < 5) {
      const delay = Math.min(1000 * Math.pow(2, queue.attempts), 30000);
      queue.attempts++;
      queue.nextRetry = Date.now() + delay;

      // Show user notification
      this.showNotification({
        type: "warning",
        title: "Connection Issue",
        message: `Retrying in ${Math.round(delay / 1000)}s...`,
        duration: delay,
      });

      // Schedule retry
      setTimeout(() => {
        if (error.context.retry) {
          error.context.retry();
        }
      }, delay);

      return { retry: true, delay };
    } else {
      // Max retries reached
      this.showNotification({
        type: "error",
        title: "Connection Failed",
        message: "Unable to connect to server. Please check your connection.",
        actions: [
          {
            label: "Retry Now",
            action: () => {
              queue.attempts = 0;
              error.context.retry?.();
            },
          },
        ],
      });

      return { retry: false, maxRetriesReached: true };
    }
  }

  async handleRateLimit(error) {
    const retryAfter = error.headers?.["retry-after"] || 60;

    this.showNotification({
      type: "warning",
      title: "Rate Limited",
      message: `Too many requests. Please wait ${retryAfter} seconds.`,
      duration: retryAfter * 1000,
    });

    // Auto-retry after delay
    if (error.context.retry) {
      setTimeout(() => {
        error.context.retry();
      }, retryAfter * 1000);
    }

    return { retry: true, delay: retryAfter * 1000 };
  }

  showNotification(config) {
    // Create notification element
    const notification = document.createElement("div");
    notification.className = `notification notification--${config.type}`;
    notification.innerHTML = `
            <div class="notification__header">
                <span class="notification__title">${config.title}</span>
                <button class="notification__close" aria-label="Close">×</button>
            </div>
            <div class="notification__message">${config.message}</div>
            ${
              config.actions
                ? `
                <div class="notification__actions">
                    ${config.actions
                      .map(
                        (a) => `<button class="btn btn--sm">${a.label}</button>`
                      )
                      .join("")}
                </div>
            `
                : ""
            }
        `;

    // Add to DOM
    const container =
      document.getElementById("notifications") ||
      this.createNotificationContainer();
    container.appendChild(notification);

    // Animate in
    requestAnimationFrame(() => {
      notification.classList.add("notification--visible");
    });

    // Setup close button
    notification
      .querySelector(".notification__close")
      .addEventListener("click", () => {
        this.removeNotification(notification);
      });

    // Setup action buttons
    if (config.actions) {
      notification
        .querySelectorAll(".notification__actions button")
        .forEach((btn, i) => {
          btn.addEventListener("click", () => {
            config.actions[i].action();
            this.removeNotification(notification);
          });
        });
    }

    // Auto-remove
    if (config.duration !== Infinity) {
      setTimeout(() => {
        this.removeNotification(notification);
      }, config.duration || 5000);
    }
  }

  removeNotification(notification) {
    notification.classList.remove("notification--visible");
    setTimeout(() => notification.remove(), 300);
  }

  createNotificationContainer() {
    const container = document.createElement("div");
    container.id = "notifications";
    container.className = "notifications-container";
    document.body.appendChild(container);
    return container;
  }
}
```

**Why Comprehensive Error Handling**:

- Better user experience
- Automatic recovery when possible
- Clear error communication
- Debugging information preserved

## Repository Structure for Web Interface Fix

```
de_onderbuik_v3/
│
├── interfaces/
│   └── web/
│       ├── templates/                    # [RESTRUCTURE]
│       │   ├── base.html                # [REWRITE] 50 lines max
│       │   ├── pages/                   # [CREATE]
│       │   │   ├── index.html          # [REWRITE] 80 lines max
│       │   │   ├── chat.html           # [CREATE] 60 lines
│       │   │   └── events.html         # [CREATE] 60 lines
│       │   ├── components/             # [CREATE] Reusable components
│       │   │   ├── chat_message.html
│       │   │   ├── log_entry.html
│       │   │   ├── event_card.html
│       │   │   ├── upload_form.html
│       │   │   └── filter_bar.html
│       │   └── partials/               # [RESTRUCTURE] HTMX responses
│       │       ├── chat_stream.html
│       │       ├── log_stream.html
│       │       ├── job_status.html
│       │       └── error_message.html
│       │
│       ├── static/                      # [RESTRUCTURE]
│       │   ├── css/
│       │   │   ├── main.css           # [CREATE] Import aggregator
│       │   │   ├── design-tokens.css  # [CREATE] CSS variables
│       │   │   ├── reset.css         # [CREATE] Normalize styles
│       │   │   ├── utilities.css     # [CREATE] Utility classes
│       │   │   ├── components.css    # [CREATE] Component styles
│       │   │   ├── layout.css       # [CREATE] Layout styles
│       │   │   └── fonts.css        # [CREATE] Font declarations
│       │   │
│       │   ├── js/
│       │   │   ├── app.js           # [REWRITE] ES6 module entry
│       │   │   ├── modules/         # [CREATE] JavaScript modules
│       │   │   │   ├── state.js     # [CREATE] State management
│       │   │   │   ├── stream.js    # [CREATE] SSE management
│       │   │   │   ├── chat.js      # [CREATE] Chat controller
│       │   │   │   ├── logs.js      # [CREATE] Log controller
│       │   │   │   ├── resize.js    # [CREATE] Panel resizing
│       │   │   │   ├── virtual-scroll.js # [CREATE] Virtual scrolling
│       │   │   │   ├── error-handler.js  # [CREATE] Error handling
│       │   │   │   └── htmx-config.js    # [CREATE] HTMX setup
│       │   │   └── vendor/          # [CREATE] Third-party
│       │   │       ├── htmx.min.js
│       │   │       └── htmx-sse.js
│       │   │
│       │   └── fonts/              # [RESTRUCTURE]
│       │       ├── BerkeleyMono-Regular.woff2
│       │       ├── BerkeleyMono-Regular.woff
│       │       ├── BerkeleyMono-Bold.woff2
│       │       └── BerkeleyMono-Bold.woff
│       │
│       └── security/               # [EXTEND]
│           └── web_sanitizer.py   # [CREATE] Web-specific sanitization
│
├── api/
│   └── routes/
│       ├── static.py              # [CREATE] Static file serving
│       └── templates.py           # [CREATE] Template rendering
│
└── tests/
    └── ui/
        ├── test_templates.py      # [EXTEND] Template tests
        ├── test_javascript.py     # [CREATE] JS module tests
        ├── test_css.py           # [CREATE] CSS validation
        └── test_security.py      # [EXTEND] XSS prevention tests
```

## Implementation Checklist

### Phase 1: Template Decomposition (Day 1-2)

- [ ] Break index.html into base + pages + components
- [ ] Create component templates (30 lines max each)
- [ ] Set up template inheritance properly
- [ ] Remove ALL inline JavaScript from templates
- [ ] Remove ALL inline styles from templates
- [ ] Set up CI check for template line limits

### Phase 2: JavaScript Modularization (Day 2-3)

- [ ] Create ES6 module structure
- [ ] Implement centralized state management
- [ ] Extract global variables into state
- [ ] Create focused controller modules
- [ ] Implement proper event handling
- [ ] Remove all global variables
- [ ] Add JSDoc documentation

### Phase 3: HTMX Optimization (Day 3-4)

- [ ] Configure HTMX properly
- [ ] Use hx- attributes instead of manual JS
- [ ] Implement proper SSE with HTMX
- [ ] Remove unnecessary event listeners
- [ ] Let HTMX handle DOM updates
- [ ] Add proper loading states

### Phase 4: CSS Architecture (Day 4-5)

- [ ] Create design token system
- [ ] Build utility class library
- [ ] Component-based styles
- [ ] Remove all !important
- [ ] Fix media queries
- [ ] Implement CSS custom properties properly

### Phase 5: Performance Optimization (Day 5-6)

- [ ] Implement virtual scrolling for logs
- [ ] Add request debouncing
- [ ] Implement lazy loading
- [ ] Add proper caching headers
- [ ] Optimize font loading
- [ ] Minimize reflows

### Phase 6: Security Hardening (Day 6-7)

- [ ] Implement proper XSS prevention
- [ ] Add CSRF protection
- [ ] Set security headers
- [ ] Implement rate limiting UI
- [ ] Add input validation
- [ ] Security audit

### Phase 7: Error Handling (Day 7-8)

- [ ] Implement error handler class
- [ ] Add retry logic with backoff
- [ ] Create user-friendly error messages
- [ ] Add error recovery flows
- [ ] Implement offline handling
- [ ] Add error logging

### Phase 8: Testing & Documentation (Day 8-9)

- [ ] Unit tests for JS modules
- [ ] Integration tests for HTMX
- [ ] CSS validation tests
- [ ] Security tests
- [ ] Performance benchmarks
- [ ] Documentation update

## Testing Requirements

```javascript
// Test requirements for refactored interface
describe("Web Interface Tests", () => {
  test("No template exceeds 100 lines", async () => {
    const templates = await getTemplateFiles();
    templates.forEach((template) => {
      const lineCount = countLines(template);
      expect(lineCount).toBeLessThanOrEqual(100);
    });
  });

  test("No global variables in JavaScript", async () => {
    const globalsBefore = Object.keys(window);
    await loadApplication();
    const globalsAfter = Object.keys(window);
    const newGlobals = globalsAfter.filter((g) => !globalsBefore.includes(g));
    expect(newGlobals).toHaveLength(0);
  });

  test("CSS uses design tokens", async () => {
    const css = await loadCSS();
    const hardcodedColors = css.match(/#[0-9a-f]{3,6}/gi);
    const notInVariables = hardcodedColors?.filter(
      (c) => !css.includes(`--color-.*:.*${c}`)
    );
    expect(notInVariables).toHaveLength(0);
  });

  test("Virtual scrolling handles 10,000 logs", async () => {
    const scroller = new LogScroller(container);
    const logs = generateLogs(10000);

    const startTime = performance.now();
    scroller.addItems(logs);
    const renderTime = performance.now() - startTime;

    expect(renderTime).toBeLessThan(100); // Under 100ms
    expect(container.querySelectorAll(".log-entry").length).toBeLessThan(100);
  });

  test("XSS prevention works", async () => {
    const maliciousInput = '<script>alert("XSS")</script>';
    const sanitized = WebContentSanitizer.sanitize_user_content(maliciousInput);
    expect(sanitized).not.toContain("<script>");
    expect(sanitized).not.toContain("alert");
  });
});
```

## Common Pitfalls to Avoid

1. **Don't half-fix** - Complete refactoring or it gets worse
2. **Don't skip tests** - Every module needs tests
3. **Don't ignore TypeScript** - Add types for better IDE support
4. **Don't keep old code** - Delete, don't comment out
5. **Don't rush deployment** - Test thoroughly first
6. **Don't forget documentation** - Update as you go
7. **Don't optimize prematurely** - Fix architecture first
8. **Don't break HTMX patterns** - Embrace server-side rendering

## Success Criteria

- ✅ No template file > 100 lines
- ✅ Zero global JavaScript variables
- ✅ All CSS uses design tokens
- ✅ Virtual scrolling for unlimited logs
- ✅ Page loads in < 500ms
- ✅ JavaScript bundle < 50KB
- ✅ HTMX handles all interactions
- ✅ Proper error recovery
- ✅ XSS prevention on all user content
- ✅ 100% test coverage for security functions
- ✅ Lighthouse score > 95
- ✅ No console errors in production

## Migration Strategy

### Week 1: Parallel Development

- Build new structure alongside old
- No breaking changes to existing code
- Test new components in isolation

### Week 2: Progressive Replacement

- Replace one page at a time
- Start with least-used pages
- Maintain backwards compatibility

### Week 3: Final Migration

- Replace index.html last
- Remove all old code
- Full testing suite
- Performance benchmarking

### Week 4: Polish & Deploy

- Bug fixes from testing
- Performance optimization
- Documentation completion
- Production deployment

## Next Steps After Fix

Once the web interface is properly architected:

1. **Add Progressive Enhancement**

   - Service worker for offline
   - WebAssembly for performance-critical paths
   - Web Components for truly reusable UI

2. **Implement A/B Testing**

   - Feature flags in state management
   - Analytics integration
   - Performance monitoring

3. **Scale Preparation**
   - CDN integration
   - Asset optimization
   - Database connection pooling
   - Horizontal scaling ready

## Conclusion

This fix transforms a 894-line disaster into a properly architected web application. By embracing HTMX's philosophy, implementing real state management, and following web best practices, we create a maintainable, performant, and secure application that can actually scale.

The key is not trying to be clever - just be good. Use boring technology correctly rather than exciting technology badly.

**Estimated Time**: 2 weeks with one developer, 1 week with two developers working in parallel.

**Risk Level**: Medium - requires careful migration to avoid breaking existing functionality.

**Reward**: A maintainable codebase that new developers can understand in hours, not weeks.
