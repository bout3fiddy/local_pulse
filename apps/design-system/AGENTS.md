# Design System Shared Styles

Use this file for work in `apps/design-system`.

## Scope

- Canonical design-system CSS modules consumed by `apps/frontend` (and shared subsets consumed by `apps/admin_platform`).
- Canonical SolidUI import surface consumed by `apps/frontend` via `@design-system/components/solidui/*`.

## Guardrails

- Keep design-system component/view CSS canonical in this directory, even when a module is currently consumed only by `apps/frontend`.
- Keep truly app-specific admin overrides in `apps/admin_platform/src/styles/design-system/components/` (for example admin-only clear-button behavior).
- Keep onboarding and avatar-crop shared primitives canonical here:
  - `apps/design-system/styles/components/_onboarding-modal.css`
  - `apps/design-system/styles/components/_avatar-crop-modal.css`
- Keep shared toast primitive canonical here:
  - `apps/design-system/styles/components/_toast.css`
- Keep shared search-results base primitives canonical here:
  - `apps/design-system/styles/components/_search-results-base.css`
- Keep frontend search-results override canonical here:
  - `apps/design-system/styles/components/_search-results.css`
- Keep SolidUI re-export entrypoints stable here:
  - `apps/design-system/components/solidui/*`
- Keep shared design-system helper re-export entrypoints stable here:
  - `apps/design-system/lib/solidui-utils.ts`
  - `apps/design-system/lib/toast/variants.ts`
- Preserve import stability in both entrypoints:
  - `apps/frontend/src/styles/index.css`
  - `apps/admin_platform/src/styles.css`
