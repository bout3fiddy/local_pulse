# Designer-Agent UI Development Workflow

## 1. Overview

This document outlines the standardized workflow for designing and implementing UI features for the `de-onderbuik` project. It is designed to create a seamless, efficient, and error-resistant process for collaboration between a non-coding **Human Designer** and an **AI Implementation Agent**.

The core principle is **Specification-Driven Development**. The designer's primary output is not a visual mockup but a structured, machine-readable "UI Specification Document." The agent's primary task is to execute this specification, using the established Design System as its guide.

This process minimizes ambiguity, eliminates ad-hoc decision-making, and creates a repeatable, scalable system for rapid UI development.

---

## 2. Roles & Responsibilities

### Human Designer

The designer is the **architect of the user experience**. They are responsible for the _what_ and the _why_.

**Key Responsibilities:**

- **Conceptualization:** Designing the look, feel, and flow of the UI. This can be done using any tool (Figma, sketches, etc.), but the final output must be the UI Spec.
- **Specification:** Authoring the `UI_SPEC.md` for each new feature or change. This is their primary deliverable.
- **Design System Maintenance:** Updating the `design_tokens.json` and `STYLE_GUIDE.md` to reflect new patterns or changes.
- **Review & Acceptance:** Reviewing the AI's implementation _against the specification_ and providing precise, corrective feedback.

### AI Implementation Agent

The agent is the **engineer of the user interface**. It is responsible for the _how_.

**Key Responsibilities:**

- **Spec Execution:** Translating the `UI_SPEC.md` into functional code.
- **Design System Adherence:** Strictly following the rules defined in the Design System (Tokens, Components, and Style Guide).
- **Component Assembly:** Using pre-existing components from the library whenever possible.
- **Component Creation:** Building new, token-driven components when required by the spec.
- **Logic Implementation:** Writing the necessary backend (Python/FastAPI) and frontend (JavaScript) code to fulfill the interaction requirements of the spec.

---

## 3. The End-to-End Workflow

The process is divided into four distinct phases.

### Phase 1: Specification (Designer)

1.  **Create a New Spec File:** For a new feature, the designer creates a new Markdown file (e.g., `docs/v3/specs/feature_collapsible_logs.md`).
2.  **Define the Feature:** The designer fills out the document using the standardized UI Specification template. The spec must be unambiguous and detailed.
3.  **Submit for Implementation:** The designer provides the path to the completed spec file to the AI Agent.

**UI Specification Template (`UI_SPEC.md`):**

```markdown
# UI Feature Spec: [Name of Feature]

**1. Layout & Structure:**

- Describes the high-level arrangement of components.
- References existing panels and grid structures.
- _Example: "This feature modifies the main layout to be a two-column grid..."_

**2. Component Breakdown:**

- Lists all components required, referencing the Component Library.
- Defines the structure and properties of any **new** components.
- _Example:_
  - **Use:** `panel.html` for the main container.
  - **Use:** `tui_box.html` with props `content=...`
  - **New Component `progress_bar`:** Defines its HTML structure and required parameters.

**3. Interaction Flow (WHEN-THEN):**

- Defines user actions and the precise system responses.
- _Example:_
  - **WHEN:** User clicks element `#upload-btn`.
  - **THEN:** The browser's native file picker must open.
  - **THEN:** The `hx-post` attribute of `#upload-form` should be triggered.

**4. Acceptance Criteria:**

- A simple checklist that defines what "done" means.
- _Example:_
  - [ ] The logs panel is visible by default.
  - [ ] Clicking the `«` button hides the logs panel.
  - [ ] The chat panel expands to fill the available space when logs are hidden.
```

### Phase 2: Implementation (AI Agent)

1.  **Acknowledge & Parse:** The agent confirms receipt of the spec and parses its contents.
2.  **Consult Design System:** The agent reads `design_tokens.json` and the `STYLE_GUIDE.md` to load the current design rules into its context.
3.  **Generate Implementation Plan:** The agent outlines the files it will create or modify to meet the spec's requirements.
4.  **Execute Plan:** The agent writes the code, assembling components and implementing logic as planned. It must not deviate from the Design System.

### Phase 3: Review (Designer & AI Agent)

1.  **Agent Delivers:** The agent presents the completed implementation for review.
2.  **Designer Validates:** The designer tests the feature, checking each item in the "Acceptance Criteria" from the spec.
3.  **Provide Corrective Feedback:** If there are issues, the feedback must be specific and reference the original spec.
    - **Bad Feedback:** "The button is too big."
    - **Good Feedback:** "The spec required `spacing.m` for the button padding, but the implementation used `spacing.l`. Please correct."
4.  **Iterate:** The agent makes the required corrections and the review cycle repeats until all acceptance criteria are met.

### Phase 4: Merge & Deploy

Once the designer formally accepts the implementation, the code is ready to be merged into the main branch and deployed.

---

## 4. Key Benefits of This Workflow

- **Clarity:** The UI Spec eliminates guesswork. The agent knows exactly what to build.
- **Consistency:** The Design System ensures every part of the UI feels cohesive.
- **Efficiency:** The designer specifies once, and the agent builds. The back-and-forth of conversational design is drastically reduced.
- **Scalability:** Any agent (or human developer) can pick up a spec and implement it correctly with minimal ramp-up time.
- **Empowerment:** It allows a non-coding designer to have precise control over the final product without writing a single line of code.
