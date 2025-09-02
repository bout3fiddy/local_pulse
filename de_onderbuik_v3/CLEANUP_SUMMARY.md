# Web Interface Cleanup Summary

## Changes Made

### 1. Mock Implementations Clearly Marked

- **`ai/graphs/chat_graph.py`**: Marked as MOCK implementation with clear comments
- **`services/processors/image_processor.py`**: Marked as MOCK implementation with clear comments
- Both files now log "[MOCK]" prefixes when initialized

### 2. Removed Unnecessary Files

#### Templates Removed

- All component templates (`components/` directory)
- All partial templates (`partials/` directory)
- Unused page templates (events, upload, help, style_guide, index)
- Base templates (base.html, index.html)
- **Kept**: Only `pages/chat.html`

#### CSS Files Removed

- All component CSS files
- Unused stylesheets (base.css, buttons.css, design-tokens.css, header.css, logs.css, main.css, utilities.css)
- Interface directory CSS
- **Kept**: `fonts.css`, `pages/chat.css`, and minimal `reset.css`

#### JavaScript Files Removed

- Unused app.js
- All module JavaScript files
- **Kept**: Only `chat.js`

#### Routes Removed

- htmx.py route file (unused HTMX endpoints)
- Removed web components directory entirely

### 3. Fixed Import Issues

- Removed references to deleted `FormValidator` from `jobs.py`
- Replaced with simple UUID validation
- Removed references to deleted `UIHelpers` from `sse.py`
- Added simple `format_sse_message` function as replacement

## Current Structure

The web interface is now minimal and focused:

```
interfaces/web/
├── routes/
│   ├── __init__.py
│   └── ui.py (simple route for chat page)
├── security/
│   └── [security modules retained for future use]
├── static/
│   ├── css/
│   │   ├── fonts.css
│   │   ├── reset.css
│   │   └── pages/
│   │       └── chat.css
│   └── js/
│       └── chat.js
└── templates/
    └── pages/
        └── chat.html
```

## Mock Services

### ChatGraph (ai/graphs/chat_graph.py)

- **Purpose**: Simulates conversation processing
- **Returns**: Pre-defined responses for various event queries
- **Replace with**: Actual LangGraph integration for production

### ImageProcessor (services/processors/image_processor.py)

- **Purpose**: Simulates OCR/vision processing
- **Returns**: Random simulated event extractions
- **Replace with**: Actual OCR/Vision API integration for production

## To Run

```bash
poetry run python -m de_onderbuik_v3.app.main
```

Then visit: http://localhost:8000

The chat interface is ready for testing with mock responses.
