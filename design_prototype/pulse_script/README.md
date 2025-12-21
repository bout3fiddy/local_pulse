# Pulse Script

A composable document design system for LocalPulse event pages, inspired by Notion's block-based architecture.

## Overview

Pulse Script transforms unstructured Context Documents (comprehensive event data) into structured, interactive event pages using a domain-specific language (DSL) composed of primitives.

## Architecture

```
pulse_script/
├── prompts/              # LLM prompts for compiler agent
│   └── compiler_agent_prompt.md
├── scripts/              # Python testing and tooling
│   └── test_compiler_models.py
└── renderer/             # Frontend rendering prototype
    ├── index.html
    ├── parser.js
    ├── primitives.js
    ├── renderer.js
    ├── sample-data.js
    └── styles.css
```

## Components

### Prompts (`prompts/`)

**`compiler_agent_prompt.md`**: System prompt for the Compiler Agent (LLM) that transforms Context Documents into Pulse Script format. Defines:

- Primitive syntax (`/text`, `/entity`, `/venue`, `/time`, `/tag`, `/value`, `/media`, `/block`, `/link`)
- Editorial voice guidelines
- Output structure (Event Document + Entity Documents)
- Composition rules

### Scripts (`scripts/`)

**`test_compiler_models.py`**: Python script for testing the compiler prompt against multiple LLM models via OpenRouter. Compares:

- Output quality
- Token usage
- Costs
- Latency

Usage:

```bash
python design_prototype/pulse_script/scripts/test_compiler_models.py
```

### Renderer (`renderer/`)

Frontend prototype for rendering Pulse Script output into interactive HTML.

**Files:**

- `index.html`: Main HTML structure
- `parser.js`: Parses Pulse Script text into structured JSON
- `primitives.js`: Renders individual primitives into HTML
- `renderer.js`: Orchestrates parsing and rendering, handles interactivity
- `sample-data.js`: Sample Pulse Script output for testing
- `styles.css`: Swiss Grid / Monochrome typographic styling

**View the prototype:**

```bash
# Serve from project root
python -m http.server 8000
# Navigate to: http://localhost:8000/design_prototype/pulse_script/renderer/
```

## Primitives

The Pulse Script DSL uses these composable primitives:

- `/text:title` - Event title
- `/text:subtitle` - Event subtitle/presenter
- `/text:description` - Main event description
- `/text:bio` - Entity biography
- `/entity[Name]` - Inline entity reference (creates interactive chip)
- `/venue[Name]` - Inline venue reference
- `/time:start` - Event start time
- `/time:end` - Event end time
- `/tag:genre` - Genre tag
- `/tag:vibe` - Vibe/mood tag
- `/tag:role` - Entity role tag
- `/tag:origin` - Entity origin tag
- `/value:price` - Ticket price
- `/media:spotify` - Spotify embed
- `/media:image` - Image embed
- `/block:lineup` - Performance lineup
- `/block:details` - Event details grid
- `/block:highlights` - Entity highlights (deprecated)
- `/link` - External link

## Design Philosophy

- **Composability**: Same primitives work at multiple levels (Event Document, Entity Documents)
- **Editorial Voice**: Rich, informative, non-flowery content that extracts maximum value from context
- **Swiss Grid Aesthetic**: Monochrome typography, justified text, structured layouts
- **Interactive**: Entity chips open popover cards with full entity details

## Workflow

1. **Context Document** (existing): Comprehensive event data from enrichment pipeline
2. **Compiler Agent** (LLM): Transforms Context Document → Pulse Script
3. **Frontend Renderer**: Parses Pulse Script → Interactive HTML

## Status

This is a **prototype** for the Pulse Script design system. The renderer demonstrates the visual design and interactivity patterns, while the compiler prompt is actively being refined through LLM testing.
