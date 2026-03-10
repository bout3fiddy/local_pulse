# Design System Shared Styles

Use this file for work in `libs/web/design-system`.

## Scope

- Canonical design-system CSS modules consumed by `services/public-runtime`.
- Canonical SolidUI import surface consumed by `services/public-runtime` via `@design-system/components/solidui/*`.

## Guardrails

- Keep design-system component/view CSS canonical in this directory, even when a module is currently consumed only by `services/public-runtime`.
- For Paper replication or design-port work, do not reconstruct screens from source snippets alone. Start the real local stack with `./scripts/local/start.sh`, inspect the live rendered page/DOM/computed styles from the running app, then translate that output into Paper. Use source files only to confirm rendering logic or resolve gaps that are not obvious from the live page.
- Keep onboarding and avatar-crop shared primitives canonical here:
  - `libs/web/design-system/styles/components/_onboarding-modal.css`
  - `libs/web/design-system/styles/components/_avatar-crop-modal.css`
- Keep shared toast primitive canonical here:
  - `libs/web/design-system/styles/components/_toast.css`
- Keep shared search-results base primitives canonical here:
  - `libs/web/design-system/styles/components/_search-results-base.css`
- Keep frontend search-results override canonical here:
  - `libs/web/design-system/styles/components/_search-results.css`
- Keep SolidUI re-export entrypoints stable here:
  - `libs/web/design-system/components/solidui/*`
- Keep shared design-system helper re-export entrypoints stable here:
  - `libs/web/design-system/lib/solidui-utils.ts`
  - `libs/web/design-system/lib/toast/variants.ts`
- Preserve import stability in `services/public-runtime/src/styles/index.css`.
- For any Python tooling/scripts touched from this area, only keep `from __future__ import annotations` when runtime-safe typing depends on postponed evaluation (for example unquoted forward references or `TYPE_CHECKING`-only type imports).
