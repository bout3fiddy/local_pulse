# Design tokens — cheat sheet

Every token lives in **`tokens/index.css`** (colour, spacing, typography,
motion, z-index, focus, radius) or **`tokens/motion.css`** (shared keyframes).
**Read this file before adding a literal or a new token.**

Automated enforcement lives in `scripts/colorTokenGuardrails.ts` and runs as
`bun run lint:tokens` — it fails CI if you add a hex/rgba/px/font-weight that
duplicates an existing scale. Before writing any literal, search here first.

## Golden rules

1. **Prefer a token over a literal.** If a scale exists that covers the value,
   use it. The lint catches the common drift categories; don't silence it.
2. **Prefer an existing token over a new one.** Duplicate tokens are bugs —
   they drift silently (e.g. two "warm-grey 12% alpha" tokens with different
   values both appear to work).
3. **New scales require same-commit migration.** If you add a scale, migrate
   every existing consumer literal that matches it in the same PR. A token
   with zero consumers is speculative generality.
4. **Component-scoped tokens are exceptions.** Only scope a token (e.g.
   `--event-filter-*`) when it expresses a relationship between sub-elements
   of a single component; never as a hiding place for a new global colour.

## Token map (the scales you can name at this point)

> The full catalogue lives in `tokens.json` — regenerate via `bun run tokens:json`.
> The sections below are a pointer to the right prefix; `grep tokens/index.css`
> for the concrete values.

### Colour

- `--color-bg-*` / `--color-fg-*` — wall (`#f6f6f3`, `#ecece7`, `#dfdfd8`) and ink (`#181816`, `#2e2e2a`, `#3a3a35`, `#4a4a44`, `#5a5a54`, `#6a6a63`) roles.
- `--color-signal`, `--color-signal-hover` — Signal yellow (`#ffd21f` / `#f2c200`), the only accent.
  - **The yellow rule:** Yellow answers "when, and where do I go next". Allowed only on: the Today column on home, the selected date on city pages, start times inside the tonight band, the "Today" mark and primary CTA on event/error pages, the current section on `/dev`, the pulse line in the logo, and the hand-drawn canal illustrations (`src/lib/ink`). Never use yellow for decoration, hover states, or text on a light ground.
- `--color-on-ink*` — foreground/rule/surface tokens on ink bands (tonight band, footer).
- `--color-action-primary*` — ink primary actions (`var(--color-hero-bg)` / `var(--color-fg-body)` / `var(--color-hero-bg-hover)`).
- `--color-accent-{red,green}`, `--color-warning` — semantic statuses (`#b3261e`, `#1f6b3a`, `#8a5a00`); legacy blue/cyan aliases resolve to ink.
- `--color-ink-a03…a30` — ink overlays (`rgba(24, 24, 22, α)`) for hairlines and tints.
- `--color-shadow-a05…a25` — cool drop-shadow alphas.
- `--color-highlight-15…90` — white highlights.
- `--color-overlay-scrim-40/50/80/85`, `--color-overlay-paper-92` — modal/lightbox backdrops.
- `--color-tag-*`, `--color-palette-*` — free-form event/tag assignment.
- `--color-{focus-ring,border,input-*}` — functional roles.
- Shadcn aliases (`--color-primary`, `--color-foreground`, …) — compat surface for `Button`/`Callout`/`Tabs`/`Input`/`Table`; resolves to the canonical tokens above.

### Paper

- `--paper-grain` — theme-tinted grain tile. `.paper-ground` in `Layout.tsx` applies it once under every route, so page wrappers stay transparent; opaque full-width bars (the header) repeat it.
- `--paper-tooth` — mask for large printed headings and yellow washes.

### Ink

- `--ink-rule`, `--ink-rule-pulse`, `--ink-stroke` — masks for section rules and current-tab strokes, drawn by the canvas pen (`bun run ink:generate`). Use the `ink-rule` class rather than the token; recolour with `--ink-rule-color`.
- `--ink-edge-across`, `--ink-edge-down` — the sides of a hand-drawn frame. Use the `ink-box` class; recolour with `--ink-box-color`.
- `--ink-chevron`, `--ink-sun`, `--ink-moon`, `--ink-ticket`, `--ink-check` — icon masks. Use `InkIcon` (the check belongs to `.city-free-checkbox`).
- `--ink-patch` — clip-path with the uneven outline of a dab of colour (selected date, Tickets button).

### Shape + typography

- `--radius-xs/sm/sm-plus/md/default/md-plus/lg/xl/full/circle` (4/6/8/10/10/12/16/20/9999/50%) — controls use `--radius-xs`; posters, yellow fills, code blocks and tables use `0`; only avatars are round.
- `--space-3xs…4xl` (0.125rem–4rem); snap to the core step — `*-plus` variants are phase-out
- `--text-display-{page,title,band,day,city,section}` — responsive Anybody display scale
- `--text-3xs…8xl` (0.5rem–2.5rem)
- `--display-weight` (`800`, named without `--font-weight-*` prefix so Chivo weight parity stays intact)
- `--font-weight-regular/medium/semibold/bold`
- `--line-height-none/tight/snug/normal/relaxed/loose`
- `--tracking-display` (`-0.01em`), `--tracking-tight/snug/wide/wider/wider-05/widest/caps-sm/caps/caps-lg/caps-xl`
- `--font-display`, `--font-sans`, `--font-mono`, `--font-serif`, `--font-logo`

### Motion

- Durations: `--duration-instant (100) / fast (150) / normal (200) / snappy (250) / slow (300) / pulse (1.5s)`
- Easing: `--ease-smooth / bounce / spring / in-out-smooth / out-expo`
- Composite: `--transition-fast / normal / slow / bounce / spring`
- Shared keyframes in `motion.css`: `popover-enter`, `modal-overlay-in/out`, `modal-content-in/out`, `modal-sheet-in/out`, `hero-reveal`, `heart-pop`, `slide-in-right`, `shimmer`, `spin`, `pulse-subtle`. Component-local keyframes stay next to their only consumer.

### Depth

- `--ring-inset-subtle/standard/medium/strong` — hairline inset ring (`a08/a12/a16/a24`)
- `--focus-ring-sm/md/lg` — ink focus shadow (for `box-shadow` focus)
- `--focus-outline` + `--focus-outline-offset` — `:focus-visible` shorthand (redefine `--focus-outline: 2px solid var(--color-signal)` on ink surfaces)
- `--shadow-flat-xs/sm`, `--shadow-elevated-sm/md`, `--shadow-lightbox` — composite drop shadows
- `--skeuo-*` — skeuomorphic bevels/rims for paper/card surfaces
- `--btn-shadow-rest/hover/active`, `--card-shadow-rest/hover`, `--modal-shadow` — ready-made composites for buttons / cards / modals

### Layout

- `--layout-container-max/narrow/pad`, `--layout-header-height`
- `--modal-width-sm/md`, `--popover-width-sm/md`
- `--hero-min-height-*`, `--hero-padding`, `--hero-search-height`, `--hero-content-max-width`
- `--control-height-xs/sm/md/lg/xl`, `--touch-target-min`
- `--icon-size-sm/md/lg`
- `--z-dropdown/sticky/modal/modal-nested/lightbox/toast`
- `--aspect-poster`, `--masonry-*`

## Quick discovery

```bash
# Find a colour token matching a value.
grep -n "<hex-or-value>" src/design-system/tokens/index.css

# Regenerate the JSON manifest (one entry per token, grouped by scale).
bun run scripts/generate-tokens-json.ts

# Run the full drift / parity / missing-token check.
bun run lint:tokens
```

## New component stylesheet

Start from this skeleton — every value on the right side of a token reference:

```css
@layer components {
  .example-card {
    @apply flex flex-col gap-2;
    padding: var(--space-lg);
    background: var(--color-bg-primary);
    border: 1px solid var(--color-border);
    border-radius: var(--radius-default);
    box-shadow: var(--shadow-flat-sm);
    transition:
      transform var(--duration-fast) var(--ease-smooth),
      box-shadow var(--duration-fast) var(--ease-smooth);
  }
  .example-card:hover {
    transform: translateY(-1px);
    box-shadow: var(--shadow-elevated-sm);
  }
  .example-card:focus-visible {
    outline: var(--focus-outline);
    outline-offset: var(--focus-outline-offset);
  }
}
```

Wire the new file into `src/styles/index.css` alongside the other `@import`s.

## Adding a new token

1. Find a candidate in this README first; often the value you want is already named.
2. If it genuinely isn't:
   - Open `tokens/index.css` and add the new token next to its siblings (keep
     alphabetical-by-suffix ordering within a scale).
   - Migrate every existing consumer literal in the same commit.
   - If the new token crosses a drift-lint category (new scale: colour / radius
     / alpha ramp / duration), add a rule to `scripts/colorTokenGuardrails.ts`
     with the exact-match map.
   - Regenerate `tokens.json` (next commit, or let CI do it).
3. Open a PR with all three changes together. A lone token addition without
   migrations will be rejected by the "speculative generality" review rule.

## When in doubt

If a value feels component-specific (e.g. the exact shade of a single hover
state that's not repeated), ask: **could another component plausibly want the
same value?** If yes, it belongs here. If no, scope it in the component CSS
and add a short comment explaining why it's a one-off.
