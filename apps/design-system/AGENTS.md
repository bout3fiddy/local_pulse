# Design System Shared Styles

Use this file for work in `apps/design-system`.

## Scope

- Shared cross-app CSS modules consumed by `apps/frontend` and `apps/admin_platform`.

## Guardrails

- Keep this directory for styles that are byte-identical and behavior-identical across both apps.
- When a stylesheet diverges by app behavior, keep it in the app-local design-system directory instead of forcing convergence here.
- Keep onboarding and avatar-crop shared primitives canonical here:
  - `apps/design-system/styles/components/_onboarding-modal.css`
  - `apps/design-system/styles/components/_avatar-crop-modal.css`
- Keep shared toast primitive canonical here:
  - `apps/design-system/styles/components/_toast.css`
- Keep shared search-results base primitives canonical here:
  - `apps/design-system/styles/components/_search-results-base.css`
- Preserve import stability in both entrypoints:
  - `apps/frontend/src/styles/index.css`
  - `apps/admin_platform/src/styles.css`
