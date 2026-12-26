# Design System

Use this file for work in `services/public-runtime/src/design-system/`.

## Read this first (agent onboarding)

When you land here, read in this order — the first two prevent the most common
drift mistakes:

1. **`tokens/README.md`** — token catalogue + rules.
2. **`./index.ts`** — the public API surface (every primitive/hook/util that
   should be imported from `@/design-system`).
3. **This file** — guardrails and boundaries (below).
4. **`tokens/index.css`** — the canonical source for every `--token` the app
   consumes. Pair with `tokens/tokens.json` (regenerate via
   `bun run tokens:json`) if you prefer structured lookup.

## Scope

- The single home for the app's design system: tokens, fonts, primitives, hooks, utilities, component/view CSS.

## Layout

- `tokens/` — Single source of truth for colour, typography, shadows, motion, spacing, z-index, focus. Split into:
  - `index.css` — the `@theme` block (consumed by Tailwind v4 + raw CSS).
  - `motion.css` — shared `@keyframes` imported by `index.css`.
  - `fonts.css` — `@font-face` declarations pointing at `../assets/fonts/`.
  - `critical.css` — the above-fold subset inlined into `<head>` at build time.
    Every token duplicated here must match its canonical value in `index.css`
    byte-for-byte (enforced by `scripts/criticalParity.ts`).
  - `README.md` — the cheat sheet.
  - `tokens.json` — generated manifest (`bun run tokens:json`).
- `assets/fonts/` — woff2 files referenced by `tokens/fonts.css`.
- `assets/paper/` — generated paper-grain tiles behind `--paper-grain` / `--paper-tooth` (`bun run grain:generate`).
- `assets/ink/` — pen-drawn SVG masks behind `--ink-rule`, `--ink-rule-pulse` and `--ink-stroke` (`bun run ink:generate`); consumed by `styles/components/_ink.css`.
- `primitives/` — UI component implementations. **Two tiers**:
  - **App-level primitives** (used across features): `ModalShell`,
    `modalPrimitives`, `FilterChip`, `Spinner`, `Skeleton`, `ErrorMessage`,
    `Toast`. Import via `@/design-system` (barrel) or
    `@/design-system/primitives/<File>` (direct).
  - **Shadcn-style devdocs primitives** (only used on `/dev`): `Button`,
    `Callout`, `Input`, `Table`, `Tabs`. Don't import these in feature code;
    use `@/components/ui/*` for domain buttons/inputs instead. These exist so
    the devdocs markdown renderer has a drop-in set of Kobalte-wired widgets.
- `hooks/` — shared UI hooks (`useMobile`, `MOBILE_BREAKPOINT`).
- `lib/` — utilities (`cn.ts`, `toast/variants.ts`).
- `styles/components/` — component-scoped CSS modules.
- `styles/views/` — long-form page CSS (`_about.css`, `_legal.css`).
- `index.ts` — barrel re-exporting the public API. Add/remove entries here in
  the same commit that adds/removes a primitive.

## Guardrails

- Consume from `@/design-system` (barrel) or `@/design-system/...` sub-paths. Do not reintroduce a `@design-system/*` alias — `@/*` already resolves to `src/*`.
- Do not reintroduce the deleted `libs/web/design-system/` tree, the `designSystemRoot.ts` helper, or the re-export shims.
- Design-system CSS is canonical in `styles/components/` and `styles/views/`. Do not re-embed DS selectors in `../styles/index.css` or create app-local CSS copies.
- Token changes live in `tokens/index.css` (`@theme` block). Component CSS may scope its own tokens (e.g. `--event-filter-*`) but the base declarations belong in `styles/components/_filter-chip-base.css`.
- The legacy shadcn-style `@layer base :root { --primary: H S L; ... }` block has been removed. Shadcn primitives now resolve `bg-primary`, `text-foreground`, `border-input`, etc. through the compat aliases at the top of `@theme` in `tokens/index.css`. Don't reintroduce a parallel HSL variable layer — one source of truth only.

## Token discipline (READ BEFORE ADDING A TOKEN OR LITERAL)

- **Check `tokens/README.md` first**, then `tokens/index.css`. Before adding any new `--token`, grep `tokens/index.css` for an existing match. Duplicate tokens are bugs — they create silent drift (e.g. `--color-ink-08` and `--color-ink-a08` with different values would both appear to work).
- **Prefer existing tokens over hardcoded literals.** Before writing a hex (`#B2491F`), `rgba(...)`, `font-weight: 600`, `ms` duration, `px` spacing, or `cubic-bezier(...)` in a consuming CSS file, search `tokens/index.css` for a scale that already covers it. The `lint:tokens` pre-commit hook flags common drift categories automatically — if it catches you, don't silence it, migrate to the token.
- **New scales require same-commit migration.** If you add a new scale (`--text-*`, `--space-*`, `--shadow-*`, etc.) to `tokens/index.css`, migrate *all* existing consumer literals in the same PR. A token with no consumers is speculative generality — either inline the value back or migrate the open-coded copies in the same change.
- **Component-scoped tokens are exceptions, not defaults.** `--event-filter-*` and friends exist because they express a local relationship between component sub-elements. They are *not* a place to hide a new global color; if the value has any chance of recurring in another component, put it in `tokens/index.css`.
- **The yellow rule.** Signal yellow (`--color-signal`, `#ffd21f`) is the only accent and answers "when, and where do I go next". Allowed only on: the Today column on home, the selected date on city pages, start times inside the tonight band, the "Today" mark and primary CTA on event/error pages, the current section on `/dev`, the pulse line in the logo, and the hand-drawn canal illustrations (`src/lib/ink`). Never use `--color-signal` for decoration, hover states, or text on a light ground.
- **Flagged drift categories** (enforced by `bun run lint:tokens` — scope: `src/design-system/styles/**` AND `src/styles/**`):
  - `hex-duplicates-token` — a hex literal (`#rrggbb`) whose value matches an existing `--color-*` token.
  - `rgba-ink-alpha` — any `rgba(24, 24, 22, α)` (ink overlay). Use `--color-ink-a*`.
  - `rgba-white-highlight` — `rgba(255, 255, 255, α)` for canonical alphas. Use `--color-highlight-*`.
  - `rgba-shadow-alpha` — `rgba(0, 0, 0, α)` for canonical alphas. Use `--color-shadow-a*` (or `--color-overlay-scrim-*` for opaque backdrops).
  - `hardcoded-font-weight` — `font-weight: 400|500|600|700`. Use `--font-weight-*`.
  - `hardcoded-border-radius` — `border-radius: 4px|6px|8px|10px|12px|16px|20px`. Use `--radius-*`.
  - `focus-outline-longhand` — `outline: 2px solid var(--color-focus-ring);`. Use `outline: var(--focus-outline);` + `outline-offset: var(--focus-outline-offset);`.
  - `critical-parity` — token values duplicated in `tokens/critical.css` must match their canonical definition in `tokens/index.css`.
  Add new rules to `scripts/colorTokenGuardrails.ts` when a new scale graduates to load-bearing status. Use `/* lint-tokens-ignore: reason */` sparingly when a value is genuinely outside the scale.
- App-level wrappers stay in `@/components/ui/` (`Button.tsx`, `Input.tsx`, `AppToaster.tsx`, `ConfirmDialog.tsx`). They wrap design-system primitives with domain-level variants. Do not inline their logic inside the primitive.
- `useMobile()` and `MOBILE_BREAKPOINT` are the canonical viewport signal; do not reintroduce magic `768` numbers elsewhere.
- `cn()` (from `lib/cn.ts`) is the canonical classname utility. Do not reintroduce a second merger or a `solidui-utils` alias.
- For Paper replication or design-port work, inspect the live rendered page (`./scripts/local/start.sh`) before translating to Paper. Do not reconstruct screens from source snippets alone.
