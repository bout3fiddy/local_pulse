# Event Expansion "Staging" Investigation (2026-02-07)

## Context / User-Visible Bug

On desktop web, opening event expansion from the poster grid (and sometimes from Featured) still has a hitch:

- Click poster card
- Poster image animates smoothly
- Then the *card* expansion lags/glitches and the poster grid shows/bleeds behind for a moment
- Inner expansion UI appears after the hitch
- Closing the expansion back to the grid is much smoother than opening

## User Directives / Desired UX (As Stated)

These are the concrete directives and clues provided during the iteration. This is intentionally verbose so another model can replay the reasoning and constraints.

### Core expansion vision

- The open animation is currently wrong: you click, it expands, but there is a short lag where you can see the poster grid “glitching at the back” before the expansion renders.
- Close animation is smoother than open; the opening path is the problem.
- The expansion should **“come out of the poster”**. The transition should feel like the *poster card itself* is morphing/expanding into the expansion view.
- You want the **entire card** to be “staging style” (not just the image).
- You want the UI to behave like there is **only one Event Expansion card** and you can “minimize” it into:
  - the poster grid card (PosterCard)
  - the featured card (FeaturedCarouselCard)

In other words: PosterCard and FeaturedCarouselCard are “states” of the same primitive. The transition should be as seamless as expanding the borders of the card and revealing already-present inner content (not mounting content after the move).

### Observed glitch clues

- On some rows (ex: “row 3”), the image transition visually goes **below** the poster grid, then expands up into the expansion. That suggests the expanded element is not immediately “promoted” above the grid/stacking context.
- You described the broken open sequence as:
  1. image expands first (smooth)
  2. card expands later (laggy); grid/other poster images appear overlaid behind it
  3. expansion inner components appear

### Requirements / constraints

- Desktop web is the primary pain point.
- Mobile should also be smooth, but it’s less noticeable because only one card is visible at a time.
- Featured card must behave equivalently: anything done to PosterCard needs a similar approach for FeaturedCarouselCard, and it should be non-redundant (shared primitive/components).

### “Staging” inspiration you provided

You linked and referenced a demo called “staging”:

- https://github.com/raphaelsalaja/userinterface-wiki/tree/a0b82fcd50b6e8f44ad5c07930a4dad7f02a2f30/content/12-principles-of-animation/demos/3-staging

And pasted an example using a shared-layout-id approach (`layoutId`, `AnimatePresence`, etc.) where:

- The trigger element and dialog element share a common “identity”
- The dialog appears to grow out of the trigger
- Secondary UI is staged (hidden) until the main transform draws focus

The ask was to draw inspiration from that and apply similar ideas to Local Pulse:

- Smooth PosterCard/FeaturedCard → EventExpansion transition
- No interference from background components during the transform
- Revisiting the “core primitive” of the card itself to make the animation coherent

### Other directives captured

- “We don’t need that kind of detail about frontend components in `AGENTS.md`.”
- If a motion library is needed, you prefer anime.js.

## Desired end state (summarized)

- One expansion “entity” that morphs between minimized (grid/featured) and expanded states
- Open animation: instant promotion above grid, continuous border/size morph, reveal already-rendered interior
- Close animation: reverse morph back into the originating card
- No background/grid bleed-through, no delayed mounting pop-in

## What Was Implemented

### 1) View Transitions wrapper for open/close

Implemented a helper in `apps/frontend/src/pages/landing/useEventExpansion.ts` that wraps the open/close state update in `document.startViewTransition()` when available (and respects `prefers-reduced-motion`).

It also toggles `html.vt-active` during the transition so CSS can disable modal keyframe animations and hide secondary UI during the transform.

Rationale: View Transitions is conceptually close to the “shared identity/layoutId” pattern you referenced. It also avoids taking a dependency on a motion library while we’re still in root-cause territory.

### 2) "Staging" CSS for View Transitions

Added View Transition styling to `apps/frontend/src/styles.css`:

- Disable the UA root crossfade by forcing:
  - `html.vt-active::view-transition-old(root) { opacity: 0; animation: none; }`
  - `html.vt-active::view-transition-new(root) { opacity: 1; animation: none; }`
- Assign z-index + timing to named groups via `view-transition-class`:
  - `::view-transition-group(.event-card)` (card shell)
  - (Previously) `::view-transition-group(.event-poster)` (poster image)
- Fade/slide secondary UI (detail pane, close button) out during the transform and back in after.

Rationale: The “staging” principle in the demo is (a) a single leading transform and (b) secondary UI being hidden until after. This attempts to approximate that without rewriting the component architecture.

### 3) Shared element: card container

Added `view-transition-name` + `view-transition-class: event-card` to:

- `PosterCard` card container (`apps/frontend/src/components/PosterCard.tsx`)
- `FeaturedCarouselCard` container (`apps/frontend/src/components/FeaturedCarousel.tsx`)
- Expansion modal content shell (`apps/frontend/src/components/EventExpansion.tsx`)
- The staged loading fallback shell (`apps/frontend/src/pages/Landing.tsx`)

To avoid collisions between featured vs grid instances, card names include the source:

- `poster-card-grid-<poster_id>`
- `poster-card-featured-<poster_id>`

Rationale: This is the “entire card should be staging style” request. Previously only the image had shared motion; this adds a card-level identity so the card outline/shape can be the shared element.

### 4) Loading fallback that preserves staging

Because `EventExpansion` is lazy-loaded, a "staged" fallback was added in `apps/frontend/src/pages/Landing.tsx` using `ModalShell` + a poster pane. This ensures we don’t show the raw grid while the chunk loads and that the expansion shell is present for the transition.

Rationale: Your bug report included “then the components in the image are rendered” after the hitch. One plausible contributor is chunk/load + mount cost. This fallback is an attempt to keep the “single entity” present immediately while the heavier expansion detail loads.

### 5) Poster pane extracted as a shared primitive

Created `apps/frontend/src/components/EventExpansionPosterPane.tsx` so the expansion poster side (media + date badge + badges) is shared between:

- The loading fallback
- The real expansion component

This was meant to reduce mismatches between the "start" and "end" DOM trees during transitions.

### 6) Removed image-level shared element (attempt to fix “holes”)

Initially, the poster image (and primary media image) were also given a `view-transition-name` so the image would move as a shared element. This can create a pathological case where:

- The card snapshot excludes the named descendant
- The “hole” shows the underlying grid/root snapshot during the transform

Given the user-reported artifact (grid bleeding behind the card), the implementation was changed to **only name the card**, and remove image-level view transition names:

- `PosterImage` no longer sets `view-transition-name` on `<img>`
- `PosterMediaGallery` no longer sets `view-transition-name` on its primary media
- `EventExpansionPosterPane` no longer passes a transition name down

Rationale: Your observed artifact (“image smooth, then card lags and grid shows through”) looks like a descendant is being animated independently and the parent is rendered with a missing region during the transform.

### 7) Prevent “second” modal animations after the transition

The modal system uses keyframe animations when `[data-expanded]` / `[data-closed]` are set.

Even if those are disabled during `html.vt-active`, they can still "start late" after `vt-active` is removed (because the computed `animation` property changes from `none` to the keyframed value).

To address that:

- `useEventExpansion` sets `html.vt-supported` when `document.startViewTransition` exists
- `apps/frontend/src/styles/design-system/components/_modal-shell.css` disables overlay/content keyframes for the expansion modal whenever `html.vt-supported` is present

Rationale: This was specifically aimed at eliminating the “card expands later” feeling caused by a delayed keyframe entrance after the shared-element transform completes.

## What Worked

- All code changes are passing:
  - `cd apps/frontend && bun run typecheck`
  - `cd apps/frontend && bun run test`
  - `uv run pytest`
  - `uv run prek run --all-files`

- DateBadge now renders a same-month range (example in the screenshot: FEB 15 - 23) with a single month bar and no internal whitespace gap between month labels.
  - `apps/frontend/src/utils/date.ts` now returns `isSameMonthRange`
  - `apps/frontend/src/components/ui/DateBadge.tsx` uses that to render a one-month header variant

Additional note on the DateBadge directive: you asked whether differing months would introduce a visible whitespace gap and asked for a consistent red “end-to-end month span”. The implementation renders a single red month header row and uses a separator glyph in the same row; there isn’t a white gap between the month labels within the header.

## What Did Not Work (Remaining Issue)

Despite the above, the user is still seeing an open-transition hitch/glitch on desktop:

- The card does not feel like it is "promoted above the grid" immediately
- There is still visible interference from the grid during the opening animation
- The overall result does not meet the “staging-style, one-card-primitive” bar

In short: this approach did not deliver the design goal (“one card entity, reveal already-rendered inner components”) and the open sequence still reads as a multi-step animation.

## Current Hypotheses (Why It Still Glitches)

These are the most plausible explanations based on how View Transitions and our UI are structured:

1. **Promoting above the grid is not guaranteed with View Transitions alone**
   The View Transition pseudo-elements exist outside the normal DOM flow, but the combination of:
   - Masonry layout reflow
   - Modal portal insertion
   - Overlay/backdrop composition
   can still lead to a frame where the grid snapshot is visible in an unexpected layer order.

2. **Different DOM trees (grid card vs fullscreen expansion)**
   Even with a shared `view-transition-name`, the “from” and “to” nodes have very different layout constraints:
   - Grid card: constrained, in a masonry layout, with hover transforms
   - Expansion: fullscreen dialog content
   That mismatch can produce a delayed paint/layout settle where the browser resolves the final snapshot later than the image.

3. **Masonry measurement / reflow during click**
   The grid layout uses ResizeObserver + measurement (see `PosterGrid.tsx` and masonry items). On click, scroll locking + modal insertion may cause layout invalidation.

4. **The desired effect is closer to a FLIP transform than a View Transition**
   The user’s vision is “single card primitive” where minimized vs expanded are states of the same entity.
   View Transitions can help, but a true FLIP-style overlay promotion (fixed-position clone) may be required to get the "always above grid, borders expanding" feel.

## Suggested Next Direction (For a Follow-Up / Different Model)

Implement an explicit "promote to overlay" FLIP animation:

1. On click, capture the source card bounding rect and computed border radius.
2. Render a fixed-position overlay card (single expansion primitive) immediately, positioned at the source rect.
3. Hide the source card (visibility/opacity) to prevent double-render.
4. Animate overlay card transform/size to fullscreen (and reverse on close).
5. Keep inner expansion UI mounted (or staged) so it’s revealed, not mounted after.

This can be done with:

- No library (manual `requestAnimationFrame` + CSS transitions)
- Or a small animation lib (anime.js is acceptable per preference)

## Notes

## Follow-Up Implementation: "Cleanest Path" (2026-02-08)

After reviewing the bundle and the investigation note, you provided a concrete diagnosis and asked to proceed with the “cleanest path” approach:

- Promote the expansion above everything immediately (no grid bleed)
- Treat the effect as a **mask/clip problem** (“curtain reveal”), not a snapshot problem
- Use anime.js if we need a motion library
- Unify the open/close into one coherent staging animation (avoid mixing multiple animation systems)

### What Changed (Compared To The View Transitions Attempt)

1. **Stopped using View Transitions for EventExpansion open/close**
   - Removed the `document.startViewTransition()` wrapper and the `vt-active/vt-supported` coordination.
   - The open/close animation is now driven by a single system: anime.js + CSS variables.

2. **Captured an explicit anchor rect + border radius at click time**
   - When a poster card is clicked, we capture:
     - the card’s `getBoundingClientRect()` (top/left/width/height)
     - the computed `borderTopLeftRadius` (as a px value)
   - This anchor is stored in expansion state and passed down to EventExpansion.
   - New types live in `apps/frontend/src/types/expansion.ts`.

3. **Hid the source card while the overlay is active**
   - Poster grid cards: `poster-card--hidden` (visibility hidden)
   - Featured carousel cards: `featured-carousel-card--hidden` (visibility hidden)
   - This avoids “double paint” where the same poster appears in the background behind the staged overlay.

4. **Replaced “shared element identity” with a clip-path staging animation**
   - The EventExpansion modal content (`.expansion-shell`) now supports CSS variable–driven clip-path:
     - `--clip-top/right/bottom/left`
     - `--clip-radius`
     - `--expansion-border-alpha` (for a temporary “card outline” while expanding/shrinking)
   - On open:
     - Set clip vars to match the source card rect (so the modal initially appears as a “window” where the card was).
     - Animate clip vars → `0px` with `spring(...)`.
     - Stage secondary UI (detail pane + close button) to fade/slide in slightly after the main transform starts.
   - On close:
     - Stage secondary UI out first.
     - Animate clip vars back to the source rect and call `onClosed()` to unmount after the exit completes.

5. **Fixed a structural jank source: scrollbar layout shift**
   - When `ModalShell` locks body scroll (`body.modal-open { overflow: hidden }`), the scrollbar disappears on desktop and the page can shift horizontally.
   - That shift is especially visible in staging animations because the overlay starts small and the background remains visible around it.
   - `ModalShell` now compensates on first modal open by adding `body.style.paddingRight = <scrollbarWidth>px`, and removes it when the last modal closes.
   - Important: used `untrack(...)` to avoid creating a reactive loop on the modal count signal.

### Files Touched (Core)

- `apps/frontend/src/pages/landing/useEventExpansion.ts`
  - Adds `expansionAnchor`, `closing`, `finishCloseExpansion`
  - Removes View Transitions wrapper
- `apps/frontend/src/pages/Landing.tsx`
  - Renders `EventExpansion` directly (no lazy/Suspense for the expansion)
  - Passes `anchor`, `closing`, `onClosed`
- `apps/frontend/src/components/EventExpansion.tsx`
  - Adds anime.js-based clip-path staging animation using `anchor` + `closing`
- `apps/frontend/src/components/PosterCard.tsx`
  - Passes `anchorEl` to `onClick` and supports `hidden`
- `apps/frontend/src/components/FeaturedCarousel.tsx`
  - Passes `{ source: 'featured', anchorEl: cardRef }` to `onEventClick`
  - Supports hidden state via `featured-carousel-card--hidden`
- `apps/frontend/src/components/ui/ModalShell.tsx`
  - Scrollbar width padding compensation (layout shift prevention)
- `apps/frontend/src/styles.css`
  - Adds `.poster-card--hidden` and `.featured-carousel-card--hidden`
  - Adds clip-path CSS variables and border pseudo-element for `.expansion-shell`
- `apps/frontend/src/styles/design-system/components/_modal-shell.css`
  - Disables keyframe entrance/exit animations for the expansion modal (to avoid mixing animation systems)

### Dependency Added

- `animejs@4.3.5` added to `apps/frontend/package.json` (and `apps/frontend/bun.lock` updated).

### Verification

- `cd apps/frontend && bun run typecheck`
- `cd apps/frontend && bunx vitest run`
- `uv run prek run --all-files`


This report focuses on the event expansion “staging” work. The branch also contains a handful of adjacent fixes that happened in the same working set (mostly to reduce perceived “hitches” due to network/mount timing), including:

- Share URLs now use `?event=<slug>` (and canonicalize to `#<slug>` on load) for in-app browser reliability
- Poster deletion emits an event so Landing can refetch without showing stale cards
- Upload API now supports abort signals and longer timeouts for ingestion uploads
- PulseEditor blocks closing during an in-flight save (to avoid half-saved state)

These are orthogonal to the core animation objective and should be triaged separately if you end up reverting the expansion work.

## Follow-Up: Faster Expansion + Close Rollback (2026-02-08)

You requested two additional tweaks after the initial anime.js staging implementation:

1. **Make the expansion ~3x faster**
2. **On cancel/close, roll back directly into the grid (no “jump to landing then scroll down”)**

### 1) Speed Increase (3x)

The open/close durations in `apps/frontend/src/components/EventExpansion.tsx` were reduced by ~3x by adjusting the constants used for:

- clip-path expansion/shrink durations
- secondary UI staging (detail pane + close button fade/slide)

This keeps the same easing/spring characteristics, but compresses the total time so the interaction feels more “instant” and less floaty.

### 2) Close Should Roll Back to the Grid (No Scroll Restoration Jank)

Observed behavior you described:

- Clicking close/cancel caused the UI to “go to landing/top” and then scroll down, instead of smoothly shrinking back to the original card.

Root cause:

- The previous close path used `closeEventHash()` (see `apps/frontend/src/utils/eventSlug.ts`), which calls `history.back()` when the hash entry is marked as an “event” history state.
- On desktop browsers, `history.back()` can trigger **scroll restoration**, which is sometimes applied after the first paint of the restored page. That produces the visible “jump to top then scroll down” effect.

Fix:

- Close button no longer calls `closeEventHash()` via the landing expansion hook.
- Instead, close uses `updateUrlHash(null)` (which does `history.replaceState(...)`) to remove the hash **without navigating back**.
- We also update the internal `hash` signal (`setHash('')`) so the UI state stays consistent with the URL.
- Importantly, URL-driven closes (browser back button) still trigger the staged exit animation: when the hash becomes empty while an expansion is open, `useEventExpansion` now sets `closing=true` and waits for `onClosed()` to clear state.

Test update:

- `apps/frontend/src/pages/landing/useEventExpansion.test.ts` was updated to assert `updateUrlHash(null)` is called on close (instead of `closeEventHash()`).

## Follow-Up: Deep Link Hash Dropped On First Load (2026-02-08)

You reported a reproducible local bug:

- Pasting/typing a deep link like `http://localhost:3000/#<event-slug>` in the address bar loads `http://localhost:3000/` (hash missing)
- The event does not open until you enter the same URL again

Most likely cause:

- A history integration (router init or similar) calls `history.replaceState(..., pathname + search)` on boot and unintentionally drops the hash fragment.
  - Since this happens during the first load, `useEventExpansion` never sees the initial slug unless the user sets the hash again after the app is already running.

Fix:

- `apps/frontend/src/index.tsx` now captures *non-auth* hash fragments on boot into `window.__LP_BOOTSTRAP_HASH__` (auth fragments still go to `__LP_AUTH_HASH__`).
- `apps/frontend/src/utils/eventSlug.ts:getUrlHash()` now falls back to consuming `__LP_BOOTSTRAP_HASH__` when `window.location.hash` is empty.
- `apps/frontend/src/pages/landing/useEventExpansion.ts` restores the hash into the URL on mount (via `updateUrlHash(slug)`) when a slug is present but the current URL has no hash.

Test coverage:

- `apps/frontend/src/utils/eventSlug.test.ts` now includes a case that simulates a stripped hash and asserts the bootstrap fallback is consumed.
