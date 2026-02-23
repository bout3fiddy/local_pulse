# Design System Shared Styles

Use this file for work in `apps/design-system`.

## Scope

- Shared cross-app CSS modules consumed by `apps/frontend` and `apps/admin_platform`.

## Guardrails

- Keep this directory for styles that are byte-identical and behavior-identical across both apps.
- When a stylesheet diverges by app behavior, keep it in the app-local design-system directory instead of forcing convergence here.
- Preserve import stability in both entrypoints:
  - `apps/frontend/src/styles/index.css`
  - `apps/admin_platform/src/styles.css`
