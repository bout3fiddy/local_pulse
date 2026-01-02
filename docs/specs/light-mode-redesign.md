# Light Mode Redesign

## 1. Title
Light Mode Redesign

## 2. Status, Owner, Date
- Status: Draft
- Owner: TBD
- Date: 2026-01-02 (updated)

## 3. Summary
- Shift the app UI from dark-mode brutal/cyber styling to a light-mode, warm editorial look.
- Replace the current accent palette (cyan/purple heavy) with a warm palette centered on gold/yellow + blue-green accents, with red and green as supporting hues.
- Introduce very subtle rounding across UI elements (4px target).
- Keep Berkeley Mono typography for now.
- Keep the SolidJS + Tailwind v4 + tokenized CSS architecture.
- Light mode is the only theme (no dark toggle).

## 4. Goals
- Light-mode visual system with warm editorial palette and strong readability (no dark mode).
- Subtle rounding that is barely perceptible but not sharp (4px target).
- Single-row header layout: logo "localPulse" with "Pulse" emphasized by color and weight, plus nav, search, and auth aligned.
- Button styles updated to avoid brutal press effects; primary filled in amber/gold and secondary outline.
- Centralize design updates via CSS tokens to minimize component churn.

## 5. Non-Goals
- No backend or API changes.
- No changes to page routes or information architecture.
- No typography change beyond Berkeley Mono for now.
- No new UI library adoption.
- No dark mode or theme toggle.

## 6. Target Users and Personas
- Event seekers browsing local events.
- Event organizers publishing events.

## 7. User Stories
- As a visitor, I want a light, calm interface that feels editorial and readable.
- As a user, I want navigation and buttons that feel cohesive and not blocky.
- As a publisher, I want upload and modal flows to match the new light theme.

## 8. User Flows
- Landing: arrive -> scan hero -> use header search/nav -> browse events -> open event details.
- Publishing: open upload modal -> step through flow -> publish -> confirmation.
- Auth: login/logout via header controls.

## 9. UX Requirements
- Single-row header with aligned logo, nav, search, and auth controls.
- Buttons use subtle hover/active treatments (no heavy translation or brutal shadows); primary filled in amber/gold and secondary outline.
- Search input is prominent and readable in light mode; outlined only (no filled background).
- Body text leans charcoal for strong readability.
- Links are underlined by default (editorial).
- Cards/panels use light borders plus very soft shadows.
- Tags/chips are filled and static (no hover effects).
- Maintain clear focus states in the new palette.
- Avoid visual fragmentation in header (no floating blocks).
- Header nav uses subtle background highlight for active state.
- Hero background keeps poster wall image with lighter overlay and blur; bottom edge fades out to page background (no hard cutoff).

### Interactive State Details
- Primary button (gold) hover: darken to #B07815, subtle lift via shadow.
- Primary button active/pressed: darken to #9A6A10, inset shadow feel.
- Secondary button (outline) hover: fill with 10% blue-green background.
- Disabled buttons: muted colors (#E8D4B0 for gold, #A8D4DE for blue-green), no pointer cursor.
- Input focus: blue-green border (#0D98BA) with subtle focus ring.
- Input error: red border (#C2182B).
- Modal backdrop: light overlay (rgba(255, 248, 240, 0.6)) with blur, not dark.
- Card hover: shadow elevation only (no scale, no glow, no border color change).
- Close button hover: red border, no rotation transform.

### Link Styling Context
- Links in body text: underlined, blue-green color.
- Links in navigation: not underlined, background highlight on active.
- Links in cards/titles: not underlined, color change on hover.

## 10. UI Design Guidance
- Palette: warm editorial; avoid cyan and purple; neutrals skew ivory/cream; body text closer to charcoal.
- Neutral scale direction (approved): ivory background #FFF8F0, warm gray surfaces #F4EDE4 and #ECE2D7, charcoal text #2B2A28.
- Primary direction: deep amber-leaning gold + blue-green (#0D98BA) as secondary; lipstick red as highlight and green as support.
- Preferred hues: yellows (gold, amber, California gold), reds (crimson, blush, lipstick), greens (#337B35, #5ea758, #47894b), blues (cobalt, blue-green #0D98BA).
- Typography: Berkeley Mono throughout (revisit later).
- Corners: very subtle rounding; 4px target.
- Overall tone: light, refined, editorial, no glow effects.
- Card hover: subtle shadow only (no heavy lift or scale).
- Header nav active: subtle background highlight (not underline).
- Links: underlined by default.
- Tags/badges: filled warm accent combinations weighted toward primary gold; no hover state.
- Cards/panels: light border plus very soft shadow.
- Search input: outlined only.
- Focus rings/inputs: blue-green (#0D98BA) for visibility on light backgrounds.

### Complete Token Values

```
/* ============================================
   BACKGROUNDS
   ============================================ */
--color-bg-primary: #FFF8F0;
--color-bg-secondary: #F4EDE4;
--color-bg-tertiary: #ECE2D7;
--color-bg-disabled: #E8E2DA;

/* ============================================
   FOREGROUNDS (TEXT)
   ============================================ */
--color-fg-primary: #2B2A28;
--color-fg-secondary: #4A4641;
--color-fg-tertiary: #5A5650;
--color-fg-disabled: #A8A29E;

/* ============================================
   BORDERS
   ============================================ */
--color-border: #D8CFC2;
--color-border-hover: #C8BFB2;

/* ============================================
   PRIMARY ACCENT: GOLD
   ============================================ */
--color-accent-primary: #C8891A;
--color-accent-gold: #C8891A;
--color-accent-gold-hover: #B07815;
--color-accent-gold-active: #9A6A10;
--color-accent-gold-disabled: #E8D4B0;
--color-accent-gold-text: #8B6914;
--color-accent-gold-10: rgba(200, 137, 26, 0.10);
--color-accent-gold-20: rgba(200, 137, 26, 0.20);

/* ============================================
   SECONDARY ACCENT: BLUE-GREEN
   ============================================ */
--color-accent-blue-green: #0D98BA;
--color-accent-blue-green-hover: #0A7A95;
--color-accent-blue-green-active: #086278;
--color-accent-blue-green-disabled: #A8D4DE;
--color-accent-blue-green-text: #0A7A95;
--color-accent-blue-green-10: rgba(13, 152, 186, 0.10);
--color-accent-blue-green-20: rgba(13, 152, 186, 0.20);

/* ============================================
   SEMANTIC: RED (Error/Destructive)
   ============================================ */
--color-accent-red: #C2182B;
--color-accent-red-hover: #A01523;
--color-accent-red-active: #7E101B;
--color-accent-red-disabled: #E8B0B6;
--color-accent-red-text: #A01523;
--color-accent-red-10: rgba(194, 24, 43, 0.10);

/* ============================================
   SEMANTIC: GREEN (Success)
   ============================================ */
--color-accent-green: #337B35;
--color-accent-green-hover: #2A6429;
--color-accent-green-active: #224F21;
--color-accent-green-text: #2A6429;
--color-accent-green-10: rgba(51, 123, 53, 0.10);

/* ============================================
   SEMANTIC: WARNING/INFO
   ============================================ */
--color-warning: #D97706;
--color-warning-10: rgba(217, 119, 6, 0.10);
--color-info: #0D98BA;
--color-info-10: rgba(13, 152, 186, 0.10);

/* ============================================
   TAG/BADGE PALETTE
   ============================================ */
--color-tag-gold: #C8891A;
--color-tag-gold-bg: rgba(200, 137, 26, 0.12);
--color-tag-blue-green: #0D98BA;
--color-tag-blue-green-bg: rgba(13, 152, 186, 0.12);
--color-tag-red: #C2182B;
--color-tag-red-bg: rgba(194, 24, 43, 0.12);
--color-tag-green: #337B35;
--color-tag-green-bg: rgba(51, 123, 53, 0.12);
--color-tag-amber: #D97706;
--color-tag-amber-bg: rgba(217, 119, 6, 0.12);
--color-tag-teal: #0F766E;
--color-tag-teal-bg: rgba(15, 118, 110, 0.12);

/* ============================================
   INPUT STATES
   ============================================ */
--color-input-bg: #FFFFFF;
--color-input-border: #D8CFC2;
--color-input-border-hover: #C8BFB2;
--color-input-border-focus: #0D98BA;
--color-input-border-error: #C2182B;

/* ============================================
   FOCUS
   ============================================ */
--color-focus-ring: #0D98BA;

/* ============================================
   SCROLLBAR
   ============================================ */
--color-scrollbar-thumb: #C8891A;
--color-scrollbar-thumb-hover: #B07815;
--color-scrollbar-track: var(--color-bg-tertiary);

/* ============================================
   PIXEL HEART (Like Button)
   ============================================ */
--color-heart-default: #D8CFC2;
--color-heart-hover: #C2182B;
--color-heart-liked: #C2182B;
--color-heart-glow: rgba(194, 24, 43, 0.4);

/* ============================================
   SHADOWS (Soft Editorial)
   ============================================ */
--shadow-soft-sm: 0 2px 6px rgba(43, 42, 40, 0.08);
--shadow-soft-md: 0 8px 20px rgba(43, 42, 40, 0.10);
--shadow-soft-lg: 0 12px 28px rgba(43, 42, 40, 0.12);
--shadow-soft-inset: inset 0 2px 4px rgba(43, 42, 40, 0.06);

/* ============================================
   MODAL/OVERLAY
   ============================================ */
--color-modal-backdrop: rgba(255, 248, 240, 0.6);
--modal-backdrop-blur: 8px;
```

### Button Specifications

**Primary button (gold):**
- Background: #C8891A
- Text: #2B2A28 (charcoal, not white - for contrast)
- Border: none
- Shadow: var(--shadow-soft-sm)
- Hover: background #B07815, shadow var(--shadow-soft-md)
- Active: background #9A6A10, shadow inset
- Disabled: background #E8D4B0, text #A8A29E

**Secondary button (outline):**
- Background: transparent
- Text: #0D98BA
- Border: 1px solid #0D98BA
- Hover: background rgba(13, 152, 186, 0.10)
- Active: background rgba(13, 152, 186, 0.20)
- Disabled: border #A8D4DE, text #A8D4DE

**Destructive button:**
- Background: #C2182B
- Text: #FFFFFF
- Hover: background #A01523
- Active: background #7E101B

Hero fade spec (assumed):
```
background-image:
  linear-gradient(180deg,
    rgba(255, 248, 240, 0) 0%,
    rgba(255, 248, 240, 0) 55%,
    rgba(255, 248, 240, 0.6) 80%,
    rgba(255, 248, 240, 1) 100%),
  url('/static/images/poster-wall.jpg');
filter: blur(6px) brightness(0.94);
```

## 11. Functional Requirements
- All core colors defined via CSS tokens in `apps/frontend/src/styles.css`.
- Components reference tokens; minimize hardcoded colors.
- Global radius token used consistently (4px).
- Header layout updated to single-row structure with subtle background highlight for active nav.
- Hero background retains poster wall with lighter overlay, blur, and bottom fade to page background.
- Primary CTA uses amber/gold fill; secondary CTA is outline.
- Default link style is underlined.
- Cards/panels use border + soft shadow tokens.
- Tag chips use filled background tokens with no hover transition.
- Search input uses outline-only styling.

## 11.5 Artifacts to Remove

The following dark-mode/cyber aesthetic elements must be removed or replaced:

### CSS Tokens to Remove
- `--shadow-brutal`
- `--shadow-brutal-sm`
- `--shadow-glow`
- `--shadow-glow-strong`
- `--shadow-glow-badge`
- `--shadow-glow-badge-hover`

### CSS Utilities to Remove
- `.shadow-brutal`
- `.shadow-brutal-sm`
- `.glow`
- `.crt-scanlines`
- `.badge-brutal`

### Color Tokens to Remove/Replace
- `--color-accent-cyan` → replace with `--color-accent-blue-green`
- `--color-accent-purple` → remove (use gold or red instead)
- `--color-palette-cyan` → remove
- `--color-palette-violet` → remove
- `--color-palette-pink` → remove
- `--color-palette-fuchsia` → remove
- `--color-palette-indigo` → remove

### Effects to Remove
- All `text-shadow` glow effects (e.g., `text-shadow: 0 0 8px ...`)
- All `box-shadow` glow effects (e.g., `0 0 20px rgba(...)`)
- `filter: drop-shadow` glow effects on icons

### Components to Redesign
- Pixel heart like button → keep pixel art, update colors (warm gray default, lipstick red on hover/liked)
- Date badge → remove brutal shadow, use soft shadow + border
- Venue badge → remove brutal shadow, use soft shadow
- Type badge → remove glow, use filled background

### Animations to Simplify
- Remove `--ease-bounce` (too playful for editorial)
- Simplify `heart-pop` animation or remove
- Remove scale transforms on card hover (use shadow elevation only)

## 11.6 Component Migration Table

| Component | Current Style | New Style |
|-----------|---------------|-----------|
| `.poster-card` | Dark bg, brutal shadow, glow border on hover, scale transform | Ivory bg, soft shadow, subtle shadow increase on hover, no scale |
| `.poster-card:hover` | `transform: scale(1.03) translateY(-6px)`, glow border | `box-shadow: var(--shadow-soft-md)` only |
| `.date-badge` | Dark bg, green border, brutal shadow, glow | Ivory bg, gold border, soft shadow |
| `.date-badge:hover` | Green fill, translate transform | Gold fill, no transform |
| `.venue-badge-city` | Green fill, brutal shadow | Gold fill, soft shadow |
| `.type-badge` | Dark bg, glow, brutal shadow | Filled warm accent, soft shadow |
| `.header-nav-link.is-active` | Green color, underline | Subtle gold background highlight |
| `.header-logo-accent` | Cyan color | Gold color |
| `.hero-title` | Green glow text-shadow | No text-shadow |
| `.hero-cta-primary` | Cyan fill, glow shadow | Gold fill, soft shadow |
| `.hero-cta-secondary` | Yellow outline, glow | Blue-green outline, no glow |
| `.spinner` | Green border | Gold border |
| `.modal-backdrop` | Dark 90% opacity | Light 60% opacity with blur |
| `.close-btn:hover` | Red border, rotate transform | Red border, no rotate |
| `.expanded-event-title` | Yellow color | Gold color |
| `.expanded-section-header` | Cyan color | Blue-green color |
| `.expanded-info-label` | Green color | Gold color |
| `.expanded-info-link` | Cyan color | Blue-green color |
| `.expanded-tag--genre` | Cyan border/color | Blue-green border/color |
| `.expanded-tag--vibe` | Purple border/color | Gold border/color |
| `.expanded-venue-section` | Cyan border, glow shadow | Blue-green border, soft shadow |
| `.expanded-artist-name` | Cyan color | Blue-green color |
| `.entity-ref` | Cyan color | Blue-green color |
| `.entity-link` | Yellow color | Gold color |
| Scrollbar | Red thumb | Gold thumb |
| Tag color cycling (6-8 colors) | Cyan/purple/green/yellow/blue/red | Gold/blue-green/red/green/amber/teal |

## 12. Data Requirements
- None.

## 13. API and Backend Requirements
- None.

## 14. Architecture and Tech Stack
- SolidJS + Vite SPA.
- Tailwind v4 utilities plus tokenized CSS.
- Global styles in `apps/frontend/src/styles.css`.
- Components in `apps/frontend/src/components`.

## 15. Security and Privacy
- No changes.

## 16. Performance and Reliability
- Avoid heavy glow or shadow effects that degrade rendering.
- Use soft, broad shadows (subtle elevation) rather than tight drop shadows.
- Keep layout changes token-driven to reduce regressions.

## 17. Accessibility

### Contrast Requirements (WCAG AA - 4.5:1 minimum for text)

| Combination | Ratio | Status |
|-------------|-------|--------|
| Primary text (#2B2A28) on background (#FFF8F0) | ~14:1 | ✓ Pass |
| Secondary text (#4A4641) on background (#FFF8F0) | ~8:1 | ✓ Pass |
| Tertiary text (#5A5650) on background (#FFF8F0) | ~5.5:1 | ✓ Pass |
| Gold accent as text: use #8B6914 (not #C8891A) | ~5:1 | ✓ Pass |
| Blue-green accent as text: use #0A7A95 (not #0D98BA) | ~4.5:1 | ✓ Pass |
| Button text on gold (#2B2A28 on #C8891A) | ~4.8:1 | ✓ Pass |

### Focus States
- Focus ring color: #0D98BA (blue-green) - visible on all backgrounds.
- Focus ring style: 2px solid with 2px offset.
- All interactive elements must have visible focus states.

### Touch Targets
- Minimum touch target: 44x44px.
- Buttons, links, and interactive elements must meet this minimum.

### Motion
- Respect `prefers-reduced-motion` for animations.
- No auto-playing animations that cannot be paused.

### Screen Reader
- Maintain semantic HTML structure.
- Ensure all images have alt text.
- Interactive elements have accessible names.

## 18. Analytics and Telemetry
- No changes.

## 19. Testing and QA
- Update visual test snapshots after redesign.
- Verify contrast and focus states across header, buttons, cards, and modals.

## 20. Rollout Plan
- Update tokens and global styles.
- Update component styles as needed.
- Validate in dev and update visual tests.

## 21. Risks and Mitigations
- Risk: low contrast in light mode. Mitigation: contrast audit of tokens.
- Risk: inconsistent rounding. Mitigation: single radius token and audit.
- Risk: hardcoded dark colors remain. Mitigation: sweep CSS and components for literals.

## 22. Open Questions
- None.

## 23. Decisions Log
- 2026-01-01: Spec slug set to `light-mode-redesign`.
- 2026-01-01: Light mode only (no theme toggle).
- 2026-01-01: Direction set to light mode and warm editorial palette.
- 2026-01-01: Palette priority: deep amber-leaning gold primary + blue-green (#0D98BA) secondary; lipstick red as highlight and green as support; avoid cyan/purple.
- 2026-01-01: Neutral scale: ivory background #FFF8F0, surfaces #F4EDE4 and #ECE2D7, charcoal text #2B2A28.
- 2026-01-01: Keep Berkeley Mono typography.
- 2026-01-01: Use very subtle rounding (4px target); single-row header with emphasized "Pulse" (bold + colored).
- 2026-01-01: Header nav active state uses subtle background highlight.
- 2026-01-01: Hero keeps poster wall with lighter overlay/blur and gradual bottom fade to page background.
- 2026-01-01: Buttons use filled primary (amber/gold) + outline secondary.
- 2026-01-01: Red used for primary CTA and highlights.
- 2026-01-01: Blue-green used as secondary accent.
- 2026-01-01: Poster card hover uses subtle shadow only.
- 2026-01-01: Tags/badges are filled and static (no hover action).
- 2026-01-01: Links are underlined by default.
- 2026-01-01: Cards/panels use light borders plus soft shadows (soft + broad).
- 2026-01-01: Search input uses outline-only styling.
- 2026-01-01: Focus rings/inputs use ivory.
- 2026-01-01: Success color uses #337B35.
- 2026-01-01: No glow effects anywhere.
- 2026-01-01: Assumed token hex values set for backgrounds, text, accents, borders, focus ring, and shadows.
- 2026-01-01: Assumed hero fade gradient and blur (bottom fade to page background).
- 2026-01-02: Focus ring changed from ivory (#FFF8F0) to blue-green (#0D98BA) for visibility.
- 2026-01-02: Tertiary text darkened from #6F6A63 to #5A5650 for WCAG AA compliance.
- 2026-01-02: Primary button text uses charcoal (#2B2A28) not white for contrast.
- 2026-01-02: Added darker accent variants for text usage (gold-text, blue-green-text).
- 2026-01-02: Defined complete button states (hover, active, disabled).
- 2026-01-02: Defined input states (hover, focus, error).
- 2026-01-02: Added warning (#D97706) and info (#0D98BA) state colors.
- 2026-01-02: Defined 6-color tag palette replacing cyan/purple cycling.
- 2026-01-02: Scrollbar thumb uses gold (#C8891A).
- 2026-01-02: Listed all cyber artifacts to remove (brutal shadows, glows, CRT scanlines).
- 2026-01-02: Added component migration table mapping old styles to new.
- 2026-01-02: Modal backdrop changed from dark (90% black) to light (60% ivory with blur).
- 2026-01-02: Card hover uses shadow elevation only (no scale transform).
- 2026-01-02: Pixel heart kept with updated colors (warm gray default #D8CFC2, lipstick red #C2182B on hover/liked).
- 2026-01-02: Entity card social icons redesigned: emojis replaced with SVG icons, displayed in horizontal row without boxes.
- 2026-01-02: Added SOCIAL_ICONS mapping in embeds.ts for SVG icon paths.
- 2026-01-02: Added website/globe icon for "Official Site" and "Website" links.
- 2026-01-02: Social icon size increased to 36x36px, hover effect changed to scale(1.1).
- 2026-01-02: Added groupConsecutiveSocialLinks() function to wrap multiple social links in flex row.
- 2026-01-02: ShareModal refactored to use external SVG files instead of inline SVG components.

## 24. Entity Card Social Icons Redesign

### Summary
Entity cards (artist/performer cards within event details) display social links (Spotify, Instagram, Facebook, Bandcamp, website, etc.). These were previously rendered as emojis stacked vertically. The redesign:
1. Replaces emojis with proper SVG icons
2. Groups consecutive social links into a horizontal row
3. Removes the box/border styling for a cleaner look
4. Adds support for "Official Site" / "Website" links with a globe icon

### Files Modified

#### `apps/frontend/src/lib/pulse-script/embeds.ts`
- Added `SOCIAL_ICONS` mapping with paths to SVG icon files
- Deprecated `SOCIAL_EMOJIS` and `PLATFORM_EMOJIS` (kept for backwards compatibility)

```typescript
export const SOCIAL_ICONS: Record<string, string> = {
  instagram: '/icons/social/instagram.svg',
  facebook: '/icons/social/facebook.svg',
  twitter: '/icons/social/x-twitter.svg',
  spotify: '/icons/social/spotify.svg',
  youtube: '/icons/social/youtube.svg',
  soundcloud: '/icons/social/soundcloud.svg',
  bandcamp: '/icons/social/bandcamp.svg',
  website: '/icons/social/website.svg',
};
```

#### `apps/frontend/src/lib/pulse-script/renderer.ts`
- Changed social link rendering from emoji spans to `<img>` tags using `SOCIAL_ICONS`
- Added detection for "Official Site", "Website", "Homepage" link text to render with globe icon
- Pattern: `/^(official\s*site|website|site|homepage|home\s*page|official)$/i`

```typescript
// Social platform link rendering
return `<a href="..." class="expanded-social-icon-link" title="${platform}">
  <img src="${SOCIAL_ICONS[platform]}" alt="${platform}" class="social-icon" />
</a>`;

// Website/Official Site link rendering
const websiteLinkPattern = /^(official\s*site|website|site|homepage|home\s*page|official)$/i;
if (websiteLinkPattern.test(token.text.trim()) && SOCIAL_ICONS.website) {
  return `<a href="..." class="expanded-social-icon-link" title="website">
    <img src="${SOCIAL_ICONS.website}" alt="website" class="social-icon" />
  </a>`;
}
```

#### `apps/frontend/src/lib/pulse-script/entities.ts`
- Changed import from `SOCIAL_EMOJIS` to `SOCIAL_ICONS`
- Updated social link rendering to use `<img>` tags
- Added website/official site link detection (same pattern as renderer.ts)

#### `apps/frontend/src/lib/pulse-script/interpreter.ts`
- Added `groupConsecutiveSocialLinks()` function to wrap multiple consecutive social icon links in a flex container
- Applied this function to entity card content for horizontal grouping

```typescript
function groupConsecutiveSocialLinks(html: string): string {
  return html.replace(
    /(<a[^>]*class="[^"]*expanded-social-icon-link[^"]*"[^>]*>.*?<\/a>\s*)+/g,
    (match) => {
      const trimmed = match.trim();
      if ((trimmed.match(/<a[^>]*expanded-social-icon-link/g) || []).length > 1) {
        return `<div class="expanded-social-links-row">${trimmed}</div>`;
      }
      return trimmed;
    }
  );
}
```

#### `apps/frontend/src/styles.css`
Updated social icon styling:

```css
.pulse-script-rendered .expanded-social-icon-link {
  @apply inline-flex items-center justify-center no-underline;
  background: transparent;
  border: none;
  transition: transform 0.2s ease, opacity 0.2s ease;
  vertical-align: middle;
  margin-right: 0.5rem;
}

.pulse-script-rendered .expanded-social-icon-link:hover {
  transform: scale(1.1);
  opacity: 0.85;
}

.pulse-script-rendered .social-icon {
  @apply flex items-center justify-center;
  width: 36px;
  height: 36px;
  border-radius: 6px;
}

/* Container for grouping consecutive social icon links in a horizontal row */
.pulse-script-rendered .expanded-social-links-row {
  @apply flex flex-wrap items-center;
  gap: 0.5rem;
  margin-top: 1rem;
  margin-bottom: 0.5rem;
}

.pulse-script-rendered .expanded-social-links-row .expanded-social-icon-link {
  margin-right: 0;
}
```

### SVG Icons Created

Located in `apps/frontend/public/icons/social/`:

| Icon | File | Description |
|------|------|-------------|
| Spotify | `spotify.svg` | Green Spotify logo on rounded rect |
| Bandcamp | `bandcamp.svg` | Cyan Bandcamp logo |
| SoundCloud | `soundcloud.svg` | Orange SoundCloud logo |
| YouTube | `youtube.svg` | Red YouTube logo |
| Website/Globe | `website.svg` | Globe with blue oceans, green continents |
| Instagram | `instagram.svg` | Gradient Instagram logo |
| Facebook | `facebook.svg` | Blue Facebook logo |
| X/Twitter | `x-twitter.svg` | Black X logo |
| WhatsApp | `whatsapp.svg` | Green WhatsApp logo |
| Telegram | `telegram.svg` | Blue Telegram logo |
| TikTok | `tiktok.svg` | Black TikTok logo |
| Snapchat | `snapchat.svg` | Yellow Snapchat logo |
| WeChat | `wechat.svg` | Green WeChat logo |
| Email | `email.svg` | Email icon |

### ShareModal Refactoring

The ShareModal component was also refactored to use external SVG files instead of inline SVG components:
- `apps/frontend/src/components/ShareModal.tsx` updated to use `<img src="/icons/social/..." />`
- All 13 tests passing

### Visual Changes

| Before | After |
|--------|-------|
| Emoji icons (🎵 📘 📷) | SVG icons (brand colors) |
| Icons stacked vertically | Icons in horizontal row |
| Box/border around each icon | No box, clean look |
| 32x32px with background | 36x36px, transparent background |
| Hover: background color change | Hover: scale(1.1) + slight opacity |

## 25. Appendix: Q and A Log
- Q1: What slug should I use for the spec file? A1: light-mode-redesign.
- Q2: Palette direction? A2: Warm editorial; avoid cyan/purple; like yellows, reds, greens (#337B35/#5ea758/#47894b), blues (cobalt/#0D98BA).
- Q3: Typography direction? A3: Keep Berkeley Mono for now.
- Q4: Rounding? A4: Very subtle rounding; barely perceptible.
- Q5: Header/buttons? A5: Single-row header (logo localPulse with "Pulse" emphasized), search, auth; keep Tailwind + tokenized CSS.
- Q6: Theme mode? A6: Light mode only.
- Q7: Palette priority? A7: Gold + blue-green (#0D98BA) with red highlights and green support.
- Q8: Hero background? A8: Keep poster wall with lighter overlay and blur; bottom fades out (no hard edge).
- Q9: Button defaults? A9: Filled primary, outline secondary.
- Q10: Radius target? A10: 4px.
- Q11: Neutrals? A11: Ivory/cream.
- Q12: Gold tone? A12: Amber-leaning.
- Q13: Red usage? A13: Primary CTA and highlights.
- Q14: Blue-green usage? A14: Secondary accent.
- Q15: Card hover? A15: Subtle shadow only.
- Q16: Primary CTA color? A16: Amber/gold.
- Q17: Logo styling? A17: "localPulse" with Pulse bold + colored.
- Q18: Header active state? A18: Subtle background highlight.
- Q19: Tags/badges? A19: Warm accent combinations weighted toward primary gold.
- Q20: Hero fade? A20: Gradual fade to page background.
- Q21: Body text color? A21: Closer to charcoal.
- Q22: Links? A22: Underlined by default.
- Q23: Cards/panels? A23: Light border + soft shadow.
- Q24: Search input? A24: Outlined only.
- Q25: Tag chips? A25: Filled, no hover action.
- Q26: Neutral scale? A26: Ivory background #FFF8F0, surfaces #F4EDE4 and #ECE2D7, charcoal text #2B2A28.
- Q27: Primary amber? A27: Deep amber.
- Q28: Focus ring color? A28: Blue-green (#0D98BA) for visibility on light backgrounds.
- Q29: Shadows? A29: Soft + broad (subtle elevation).
- Q30: Error/success colors? A30: Lipstick red for errors; success uses #337B35.
- Q31: Glow effects? A31: None anywhere.
- Q32: Final palette hex values? A32: Proposed tokens for backgrounds (#FFF8F0, #F4EDE4, #ECE2D7), text (#2B2A28, #4A4641, #6F6A63), border (#D8CFC2), accents (#C8891A, #0D98BA, #C2182B, #337B35).
- Q33: Hero fade spec? A33: Proposed gradient fade to #FFF8F0 with blur(6px) and brightness(0.94).
- Q34: Shadow system? A34: Soft, broad shadows via --shadow-soft-sm/md/lg.
