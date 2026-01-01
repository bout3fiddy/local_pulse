# Light Mode Redesign

## 1. Title
Light Mode Redesign

## 2. Status, Owner, Date
- Status: Draft
- Owner: TBD
- Date: 2026-01-01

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
- Focus rings/inputs: ivory.

Proposed token values (assumed, can be adjusted):
```
--color-bg-primary: #FFF8F0;
--color-bg-secondary: #F4EDE4;
--color-bg-tertiary: #ECE2D7;
--color-fg-primary: #2B2A28;
--color-fg-secondary: #4A4641;
--color-fg-tertiary: #6F6A63;
--color-border: #D8CFC2;

--color-accent-primary: #C8891A;
--color-accent-gold: #C8891A;
--color-accent-gold-10: rgba(200, 137, 26, 0.10);
--color-accent-gold-20: rgba(200, 137, 26, 0.20);
--color-accent-blue-green: #0D98BA;
--color-accent-red: #C2182B;
--color-accent-red-10: rgba(194, 24, 43, 0.10);
--color-accent-green: #337B35;
--color-accent-green-10: rgba(51, 123, 53, 0.10);

--color-focus-ring: #FFF8F0;

--shadow-soft-sm: 0 2px 6px rgba(43, 42, 40, 0.10);
--shadow-soft-md: 0 8px 20px rgba(43, 42, 40, 0.12);
--shadow-soft-lg: 0 12px 28px rgba(43, 42, 40, 0.14);
```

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
- Ensure light-mode contrast meets WCAG AA.
- Focus states remain visible after color updates.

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

## 24. Appendix: Q and A Log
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
- Q28: Focus ring color? A28: Ivory.
- Q29: Shadows? A29: Soft + broad (subtle elevation).
- Q30: Error/success colors? A30: Lipstick red for errors; success uses #337B35.
- Q31: Glow effects? A31: None anywhere.
- Q32: Final palette hex values? A32: Proposed tokens for backgrounds (#FFF8F0, #F4EDE4, #ECE2D7), text (#2B2A28, #4A4641, #6F6A63), border (#D8CFC2), accents (#C8891A, #0D98BA, #C2182B, #337B35).
- Q33: Hero fade spec? A33: Proposed gradient fade to #FFF8F0 with blur(6px) and brightness(0.94).
- Q34: Shadow system? A34: Soft, broad shadows via --shadow-soft-sm/md/lg.
