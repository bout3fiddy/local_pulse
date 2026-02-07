# Event Expansion "Staging" Investigation (2026-02-07)

## Context / User-Visible Bug

On desktop web, opening event expansion from the poster grid (and sometimes from Featured) still has a hitch:

- Click poster card
- Poster image animates smoothly
- Then the *card* expansion lags/glitches and the poster grid shows/bleeds behind for a moment
- Inner expansion UI appears after the hitch
- Closing the expansion back to the grid is much smoother than opening

The desired end state (per request):

- "One event expansion card primitive" whose minimized states are the PosterCard and FeaturedCard
- Transition should feel like the card borders are expanding and revealing already-rendered content
- No background/grid interference or overlay glitches during the open animation

## What Was Implemented

### 1) View Transitions wrapper for open/close

Implemented a helper in `apps/frontend/src/pages/landing/useEventExpansion.ts` that wraps the open/close state update in `document.startViewTransition()` when available (and respects `prefers-reduced-motion`).

It also toggles `html.vt-active` during the transition so CSS can disable modal keyframe animations and hide secondary UI during the transform.

### 2) "Staging" CSS for View Transitions

Added View Transition styling to `apps/frontend/src/styles.css`:

- Disable the UA root crossfade by forcing:
  - `html.vt-active::view-transition-old(root) { opacity: 0; animation: none; }`
  - `html.vt-active::view-transition-new(root) { opacity: 1; animation: none; }`
- Assign z-index + timing to named groups via `view-transition-class`:
  - `::view-transition-group(.event-card)` (card shell)
  - (Previously) `::view-transition-group(.event-poster)` (poster image)
- Fade/slide secondary UI (detail pane, close button) out during the transform and back in after.

### 3) Shared element: card container

Added `view-transition-name` + `view-transition-class: event-card` to:

- `PosterCard` card container (`apps/frontend/src/components/PosterCard.tsx`)
- `FeaturedCarouselCard` container (`apps/frontend/src/components/FeaturedCarousel.tsx`)
- Expansion modal content shell (`apps/frontend/src/components/EventExpansion.tsx`)
- The staged loading fallback shell (`apps/frontend/src/pages/Landing.tsx`)

To avoid collisions between featured vs grid instances, card names include the source:

- `poster-card-grid-<poster_id>`
- `poster-card-featured-<poster_id>`

### 4) Loading fallback that preserves staging

Because `EventExpansion` is lazy-loaded, a "staged" fallback was added in `apps/frontend/src/pages/Landing.tsx` using `ModalShell` + a poster pane. This ensures we don’t show the raw grid while the chunk loads and that the expansion shell is present for the transition.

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

### 7) Prevent “second” modal animations after the transition

The modal system uses keyframe animations when `[data-expanded]` / `[data-closed]` are set.

Even if those are disabled during `html.vt-active`, they can still "start late" after `vt-active` is removed (because the computed `animation` property changes from `none` to the keyframed value).

To address that:

- `useEventExpansion` sets `html.vt-supported` when `document.startViewTransition` exists
- `apps/frontend/src/styles/design-system/components/_modal-shell.css` disables overlay/content keyframes for the expansion modal whenever `html.vt-supported` is present

## What Worked

- All code changes are passing:
  - `cd apps/frontend && bun run typecheck`
  - `cd apps/frontend && bun run test`
  - `uv run pytest`
  - `uv run prek run --all-files`

- DateBadge now renders a same-month range (example in the screenshot: FEB 15 - 23) with a single month bar and no internal whitespace gap between month labels.
  - `apps/frontend/src/utils/date.ts` now returns `isSameMonthRange`
  - `apps/frontend/src/components/ui/DateBadge.tsx` uses that to render a one-month header variant

## What Did Not Work (Remaining Issue)

Despite the above, the user is still seeing an open-transition hitch/glitch on desktop:

- The card does not feel like it is "promoted above the grid" immediately
- There is still visible interference from the grid during the opening animation
- The overall result does not meet the “staging-style, one-card-primitive” bar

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

This report focuses on the event expansion “staging” work. The branch also contains a handful of adjacent fixes (timeouts/abort handling, poster deletion cache invalidation, share URL improvements) that are orthogonal to the expansion animation issue.
