# TUI Component Library Specification

## 1. Overview

This document provides the technical specification for the initial set of reusable UI components for the `de-onderbuik` web interface. These components are the foundational building blocks that the AI agent will use to construct all user-facing views.

All components must be implemented as Jinja2/HTML partials and stored in `/de_onderbuik_v3/interfaces/web/templates/components/`. They must adhere strictly to the styles defined in the `design_tokens.json` file.

---

## 2. Core Components

### 2.1. `panel.html`

- **Description:** The main container for a distinct section of the UI. It consists of a header and a content area.
- **Parameters:**
  - `title` (string): The text to be displayed in the panel header.
  - `content` (HTML): The content to be rendered inside the panel's body.
- **Styling:**
  - **Border:** `colors.border.default`
  - **Background:** `colors.background.panel`
  - **Header Background:** `colors.background.input` (or a darker panel shade)
  - **Header Text:** `colors.text.prompt`, `typography.fontSize.header`
- **Example Usage:**
  ```jinja
  {% include "components/panel.html" with {
      "title": "CHAT INTERFACE",
      "content": "<div>...chat content...</div>"
  } %}
  ```

### 2.2. `tui_box.html`

- **Description:** A right-aligned container for displaying AI-generated responses, styled with TUI box-drawing characters.
- **Parameters:**
  - `content` (HTML): The message content to be displayed inside the box.
  - `id` (string, optional): A unique ID for the container, useful for streaming and typewriter effects.
- **Styling:**
  - **Border:** Constructed using `tui_characters.box`.
  - **Pointer:** The `tui_characters.pointer` (`◀`) must be displayed to the left.
  - **Background:** `colors.background.input`
  - **Text:** `colors.text.default`, `typography.fontSize.body`
- **Example Usage:**
  ```jinja
  {% include "components/tui_box.html" with {
      "id": "response-123",
      "content": "Analysis complete. Event found: Cosmic Meadow."
  } %}
  ```

### 2.3. `user_prompt.html`

- **Description:** A left-aligned component for displaying a user's submitted message, styled to look like a terminal prompt.
- **Parameters:**
  - `message` (string): The user's message text.
- **Styling:**
  - **Prompt Text:** `colors.text.prompt`
  - **Message Text:** `colors.text.default`
  - **Font:** `typography.fontFamily`, `typography.fontSize.body`
- **Example Usage:**
  ```jinja
  {% include "components/user_prompt.html" with {
      "message": "Please analyze the attached poster."
  } %}
  ```

### 2.4. `system_message.html`

- **Description:** A component for displaying system-level feedback, such as status updates, confirmations, or errors.
- **Parameters:**
  - `message` (string): The text of the system message.
  - `level` (string, optional): The message level (`info`, `error`, `progress`). Defaults to `info`.
- **Styling:**
  - **Prefix:** Always starts with `[SYSTEM]`.
  - **Info Text:** `colors.text.system`
  - **Error Text:** `colors.text.error`
  - **Font:** `typography.fontSize.body`
- **Example Usage:**
  ```jinja
  {% include "components/system_message.html" with {
      "message": "Attached poster_event.jpg.",
      "level": "info"
  } %}
  ```

---

## 3. Interactive Components

### 3.1. `progress_bar.html`

- **Description:** A text-based progress bar for indicating the status of an ongoing job.
- **Parameters:**
  - `progress` (integer): A number from 0 to 100 representing the completion percentage.
- **Styling:**
  - **Characters:** Uses `█` for completed portions and `░` for remaining portions.
  - **Text Color:** `colors.text.prompt`
- **Implementation Note:** This should be dynamically updatable via HTMX polling. It is often embedded within a `system_message`.
- **Example Usage:**
  ```jinja
  {% include "components/progress_bar.html" with {
      "progress": 60
  } %}
  {# Output: [██████░░░░] 60% #}
  ```

### 3.2. `tui_button.html`

- **Description:** A standardized, TUI-styled button for interactive elements.
- **Parameters:**
  - `text` (string): The button label.
  - `id` (string, optional): A unique ID for the button.
  - `onclick` (string, optional): JavaScript to execute on click.
  - `htmx_attrs` (dict, optional): A dictionary of HTMX attributes to apply to the button.
- **Styling:**
  - **Border:** `colors.border.default`
  - **Background:** `colors.background.input`
  - **Text:** `colors.text.prompt`
  - **Hover State:** Background should change to `colors.border.focus`, text to `colors.background.main`.
- **Example Usage:**
  ```jinja
  {% include "components/tui_button.html" with {
      "text": "[↑]",
      "id": "upload-btn",
      "onclick": "triggerFileUpload()"
  } %}
  ```

This initial set of components provides a robust foundation for building the TUI chat interface. The AI agent should be instructed to build these components first, ensuring they are fully parameterized and styled according to the design tokens, before assembling them into the final layout.
