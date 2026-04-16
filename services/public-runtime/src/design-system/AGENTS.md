# Design System

Use this file for work in `services/public-runtime/src/design-system/`.

## Scope

- The single home for the app's design system: tokens, fonts, primitives, hooks, utilities, component/view CSS.
- Co-located with its only consumer. If a second frontend service appears later, extract back to `libs/` then — not before.

## Layout

- `tokens/` — CSS custom properties (`@theme`, `@layer base`), `@font-face` declarations, critical-inline subset. Single source of truth for colors, typography, shadows, motion, spacing, z-index.
- `assets/fonts/` — woff2 files referenced by `tokens/fonts.css`.
- `primitives/` — UI component implementations: SolidUI/Kobalte primitives (Button, Badge, Input, Toast, Table, Tabs, Callout), modal primitives (ModalShell, modalPrimitives), and standalone primitives (Spinner, Skeleton, FilterChip, ErrorMessage, DateBadge, TodayBadge).
- `hooks/` — shared UI hooks (`useMobile`, `MOBILE_BREAKPOINT`).
- `lib/` — utilities (`cn.ts`, `toast/variants.ts`).
- `styles/components/` — component-scoped CSS modules (24 files).
- `styles/views/` — long-form page CSS (`_about.css`, `_legal.css`).

## Guardrails

- Consume from `@/design-system/...` sub-paths. Do not reintroduce a `@design-system/*` alias — `@/*` already resolves to `src/*`.
- Do not reintroduce the deleted `libs/web/design-system/` tree, the `designSystemRoot.ts` helper, or the re-export shims.
- Design-system CSS is canonical in `styles/components/` and `styles/views/`. Do not re-embed DS selectors in `../styles/index.css` or create app-local CSS copies.
- Token changes live in `tokens/index.css` (`@theme` block). Component CSS may scope its own tokens (e.g. `--event-filter-*`) but the base declarations belong in `styles/components/_filter-chip-base.css`.
- App-level wrappers stay in `@/components/ui/` (`Button.tsx`, `Input.tsx`, `AppToaster.tsx`, `ConfirmDialog.tsx`). They wrap design-system primitives with domain-level variants. Do not inline their logic inside the primitive.
- `useMobile()` and `MOBILE_BREAKPOINT` are the canonical viewport signal; do not reintroduce magic `768` numbers elsewhere.
- `cn()` (from `lib/cn.ts`) is the canonical classname utility. Do not reintroduce a second merger or a `solidui-utils` alias.
- For Paper replication or design-port work, inspect the live rendered page (`./scripts/local/start.sh`) before translating to Paper. Do not reconstruct screens from source snippets alone.
