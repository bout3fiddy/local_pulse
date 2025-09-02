# De Onderbuik TUI Design System

## 1. Overview

This document defines the formal Design System for the `de-onderbuik` web interface. The primary goal of this system is to ensure **visual consistency**, **development velocity**, and **scalable collaboration** between human designers and AI implementation agents.

The system is built on a simple principle: **style and structure are defined once and reused everywhere**. The AI agent's primary role is to assemble pre-defined, styled components, not to invent new styles on the fly. This eliminates aesthetic drift and makes the UI predictable and maintainable.

Our Design System is composed of three core pillars:

1.  **Design Tokens:** A single, machine-readable source of truth for all stylistic values (colors, fonts, spacing).
2.  **Component Library:** A collection of reusable, self-contained UI building blocks.
3.  **Style & Interaction Guide:** Human-readable documentation that provides context and rules for using the tokens and components.

---

## 2. Pillar 1: Design Tokens

Design Tokens are the atomic units of our visual language. They are stored in a single `design_tokens.json` file at the root of the design directory. By externalizing these values from the code, we make the entire UI's aesthetic easily updatable without touching HTML or CSS.

**File Location:** `/docs/v3/audit/design/design_tokens.json`

**Structure:**
The tokens are organized semantically to describe their purpose, not their value. For example, we define `colors.text.prompt`, not `amber` or `#FFA000`. This allows a designer to change the "prompt color" without needing to know its specific implementation.

**Initial `design_tokens.json` Schema:**

```json
{
  "colors": {
    "text": {
      "default": "The standard color for body text.",
      "prompt": "The color for the user's terminal prompt and key interactive elements.",
      "system": "Color for system messages and muted text.",
      "error": "Color for error messages and critical alerts."
    },
    "background": {
      "main": "The main, outermost background of the application.",
      "panel": "Background for primary content containers.",
      "input": "Background for text input areas."
    },
    "border": {
      "default": "Standard border color for panels and components.",
      "focus": "Border color for focused or active elements."
    }
  },
  "typography": {
    "fontFamily": "The primary monospace font for the entire interface.",
    "fontSize": {
      "body": "Default text size for chat messages and content.",
      "header": "Font size for panel headers.",
      "log": "Smaller font size for dense log entries."
    }
  },
  "spacing": {
    "xs": "Extra-small spacing unit for tight layouts.",
    "s": "Small spacing unit for inner component padding.",
    "m": "Medium spacing, the default margin between elements.",
    "l": "Large spacing for separating major layout sections.",
    "xl": "Extra-large spacing for page-level padding."
  },
  "tui_characters": {
    "box": {
      "topLeft": "╭",
      "topRight": "╮",
      "bottomLeft": "╰",
      "bottomRight": "╯",
      "horizontal": "─",
      "vertical": "│"
    },
    "pointer": "◀"
  }
}
```

**Usage:**
The AI agent MUST reference this file for any style-related implementation. For example, when building a panel, it must use `colors.background.panel` and `colors.border.default`. Hard-coding hex values is strictly forbidden.

---

## 3. Pillar 2: Component Library

The Component Library is a directory of small, reusable Jinja2/HTML partials. Each file represents a single, functional piece of the UI (e.g., a button, a message bubble). These components are the Lego bricks of our interface.

**Location:** `/de_onderbuik_v3/interfaces/web/templates/components/`

**Principles:**

- **Encapsulation:** Each component should be self-contained and not rely on the styles of its parent, other than through passed parameters.
- **Parameterization:** Components should be flexible via parameters (props). For example, `tui_box.html` should accept a `content` variable.
- **Token-Driven:** All styles within a component _must_ be derived from the `design_tokens.json` file.

An initial list of required components is specified in the `COMPONENT_LIBRARY_SPEC.md` document.

---

## 4. Pillar 3: Style & Interaction Guide

This is a human-readable Markdown document that serves as the "manual" for the design system. It provides the _why_ behind the _what_ defined in the tokens and components. A designer can update this guide to provide contextual instructions to the AI agent.

**Location:** `/docs/v3/audit/design/STYLE_GUIDE.md`

**Content:**

- **Usage Guidelines:** Explains when and how to use each component.
  - _Example: "Use a `system_message` for non-interactive status updates. For user-initiated errors, use a `tui_box` with the `colors.text.error` token."_
- **Interaction Patterns:** Defines standard UX flows.
  - _Example: "All file uploads, whether from the `[↑]` button or drag-and-drop, must trigger a `system_message` confirming the filename, followed by a progress indicator."_
- **Aesthetic Principles:** High-level rules that guide the TUI look and feel.
  - _Example: "Avoid graphical icons. Use Unicode characters or text-based symbols (e.g., `[↑]`) for interactive elements."_

This guide is the primary document the AI should consult when it needs to understand the _intent_ behind a design request, especially when the request is ambiguous or requires a new pattern to be established.
