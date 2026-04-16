# Design System

Use this file for work in `services/public-runtime/src/design-system/`.

## Scope

- The single home for the app's design system: tokens, fonts, primitives, hooks, utilities, component/view CSS.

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

## Token discipline (READ BEFORE ADDING A TOKEN OR LITERAL)

- **Check `tokens/index.css` first.** Before adding any new `--token`, grep `tokens/index.css` for an existing match. Duplicate tokens are bugs — they create silent drift (e.g. `--color-ink-08` and `--color-ink-a08` with different values would both appear to work).
- **Prefer existing tokens over hardcoded literals.** Before writing a hex (`#B2491F`), `rgba(...)`, `font-weight: 600`, `ms` duration, `px` spacing, or `cubic-bezier(...)` in a consuming CSS file, search `tokens/index.css` for a scale that already covers it. The `lint:tokens` pre-commit hook flags common drift categories automatically — if it catches you, don't silence it, migrate to the token.
- **New scales require same-commit migration.** If you add a new scale (`--text-*`, `--space-*`, `--shadow-*`, etc.) to `tokens/index.css`, migrate *all* existing consumer literals in the same PR. A token with no consumers is speculative generality — either inline the value back or migrate the open-coded copies in the same change.
- **Component-scoped tokens are exceptions, not defaults.** `--event-filter-*` and friends exist because they express a local relationship between component sub-elements. They are *not* a place to hide a new global color; if the value has any chance of recurring in another component, put it in `tokens/index.css`.
- **Flagged drift categories** (enforced by `bun run lint:tokens`): 6-digit hex literals that duplicate an existing `--color-*` token's value; `rgba(31, 24, 20, α)` literals (should use `--color-ink-a*`); `font-weight: 400|500|600|700` numerics (should use `--font-weight-*`). Add new rules to `scripts/colorTokenGuardrails.ts` when a new scale graduates to load-bearing status.
- App-level wrappers stay in `@/components/ui/` (`Button.tsx`, `Input.tsx`, `AppToaster.tsx`, `ConfirmDialog.tsx`). They wrap design-system primitives with domain-level variants. Do not inline their logic inside the primitive.
- `useMobile()` and `MOBILE_BREAKPOINT` are the canonical viewport signal; do not reintroduce magic `768` numbers elsewhere.
- `cn()` (from `lib/cn.ts`) is the canonical classname utility. Do not reintroduce a second merger or a `solidui-utils` alias.
- For Paper replication or design-port work, inspect the live rendered page (`./scripts/local/start.sh`) before translating to Paper. Do not reconstruct screens from source snippets alone.
