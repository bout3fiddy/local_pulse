# Frontend Agent Notes

Use this file for work in `services/public-runtime`.

## Focus areas

- SPA UX/search flows, FastAPI frontend API routes, SEO/canonical rendering, and `/dev` onboarding UX.

## Guardrails

- Keep event canonical URL behavior consistent between backend SEO builders and frontend slug utilities.
- Preserve JSON-LD escaping behavior in SEO HTML generation.
- Keep `services/public-runtime/scripts/*` aligned with toolchain wiring: `check-color-tokens.ts` and `check-ui-guardrails.ts` back `prek` frontend hooks and must cover shared design-system CSS under `libs/web/design-system/styles/*`.
- Reuse existing SolidUI/Kobalte wrapper components (for example `ModalShell`) instead of introducing direct raw dialog primitives in feature components.
- For `/dev`, keep flat visual overrides and interaction behavior scoped to existing page-specific style selectors.
- Use `runWithoutScrollJump` patterns for click-driven state transitions on `/dev` where browser scroll resets are known.
- Keep the global stylesheet entrypoint at `services/public-runtime/src/styles/index.css`; do not reintroduce root-level `services/public-runtime/src/styles.css`.
- Keep SolidUI bridge tokens and MCP flat-page utility rules in `services/public-runtime/src/styles/index.css`; do not reintroduce `services/public-runtime/src/styles-solidui.css`.
- Keep shared component/view CSS in `libs/web/design-system/styles/*` and import shared files from that location in `frontend`.
- Keep design-system component CSS single-sourced in `libs/web/design-system/styles/components/*`; do not reintroduce frontend-local copies under `services/public-runtime/src/styles/design-system/components/`.
- Do not reintroduce app-local copies for shared styles (`_auth`, `_autocomplete`, `_profile-menu`); keep those canonical in `libs/web/design-system/styles/components/`.
- Keep toast styling canonical in `libs/web/design-system/styles/components/_toast.css`; do not reintroduce app-local `src/styles/design-system/components/_toast.css`.
- Keep modal-shell primitives canonical in `libs/web/design-system/styles/components/_modal-shell.css`; do not reintroduce app-local `_modal-shell.css` copies.
- Keep onboarding/avatar-crop primitives canonical in `libs/web/design-system/styles/components/_onboarding-modal.css` and `libs/web/design-system/styles/components/_avatar-crop-modal.css`; do not reintroduce app-local `_onboarding-modal.css` or `_avatar-crop-modal.css` copies.
- Keep legal long-form view styling canonical in `libs/web/design-system/styles/views/_legal.css`; do not reintroduce app-local `src/styles/design-system/views/_legal.css`.
- Keep toast renderer mounting app-level via `services/public-runtime/src/components/ui/AppToaster.tsx` in `services/public-runtime/src/components/layout/Layout.tsx`; avoid page-local `<Toaster>` mounts.
- Keep the canonical toast dispatch path in `services/public-runtime/src/lib/toast/runtime.ts`; treat `services/public-runtime/src/stores/toast.ts` as compatibility-only and do not reintroduce `ToastContainer.tsx` or parallel toast runtimes.
- Keep `services/public-runtime/src/components/ui/ModalShell.tsx` aligned with Kobalte-managed scroll locking (`preventScroll`); do not reintroduce manual `document.body.style.paddingRight` compensation logic.
- Keep mobile sheet behavior aligned with the app mobile breakpoint: `services/public-runtime/src/hooks/useMobile.ts` uses `768px`, so shared modal-sheet CSS must not drift to a narrower breakpoint without an explicit UX decision.
- Keep `services/public-runtime/src/components/AuthModal.tsx` directly composed on `ModalShell` (`Dialog` header primitives) rather than reintroducing a `BaseModal` wrapper for auth-only modal flow.
- Keep `services/public-runtime/src/components/OnboardingModal.tsx` directly composed on `ModalShell` rather than routing through `BaseModal`; preserve crop-modal close-guard behavior and onboarding footer action layout.
- Keep pure UploadModal media/draft state normalization helpers in `services/public-runtime/src/components/UploadModal/uploadStateUtils.ts`; keep `useUploadModalState.ts` focused on orchestration.
- Keep UploadModal published-poster optimistic-delete state in `services/public-runtime/src/components/UploadModal/usePublishedPostersState.ts`; keep `useUploadModalState.ts` orchestration-focused.
- Keep UploadModal media mutations, file picker, and preview-hash state grouped in `services/public-runtime/src/components/UploadModal/useUploadMedia.ts`; keep `useUploadModalState.ts` focused on flow orchestration.
- Keep UploadModal draft selection/retry/delete/publish-preview and metadata-step autosave/draft persistence grouped in `services/public-runtime/src/components/UploadModal/useUploadDrafts.ts`; keep `useUploadModalState.ts` focused on modal lifecycle and hook composition, and `StepMetadata.tsx` focused on form rendering and field handlers.
- Keep UploadModal processing/start-upload orchestration and progress-step upload/polling side effects grouped in `services/public-runtime/src/components/UploadModal/useUploadProcess.ts`; keep `useUploadModalState.ts` focused on modal lifecycle and `StepProgress.tsx` focused on presentation.
- Keep frontend SolidUI consumption on the design-system import surface (`@design-system/components/solidui/*`); preserve `services/public-runtime/src/components/solidui/*` as implementation modules until standalone package extraction is complete.
- Keep `services/public-runtime/src/components/ui/Button.tsx` as the canonical app-level Button with variant/size classes and loading state; do not create parallel button primitives.
- Use `services/public-runtime/src/components/ui/Button.tsx` (`variant=\"icon\"`) for icon-button interactions; do not reintroduce `services/public-runtime/src/components/ui/IconButton.tsx`.
- Keep Spotify/SoundCloud/YouTube embed rendering canonical in `services/public-runtime/src/components/ui/EmbedIframe.tsx` (iframe + platform detection) and `services/public-runtime/src/components/ui/EditableEmbed.tsx` (change/remove toolbar + URL input). Both `pages/event/EventPage.tsx` (live + edit mode) and `pages/publish/DraftEventPage.tsx` import these; do not reintroduce inline `<iframe>` embed components. Platform detection + URL builders live in `src/lib/embeds/` (barrel `@/lib/embeds`); `resolveToEmbedUrl` returns the narrow `ResolvedEmbed` type (`{ url, platform: EmbedPlatform }`) so callers do not need to cast.
- Time rendering is venue-local across the frontend. `services/public-runtime/src/utils/date.ts` exposes `VENUE_TIMEZONE = 'Europe/Amsterdam'` and a `getZonedDate` helper; `formatTime`, `formatTime2Digit`, `formatTime24h`, `formatTimeRange24h`, `zonedDayIndex`, `toDatetimeLocalValue`, and `fromDatetimeLocalValue` all respect it. Do not reintroduce `getUTCHours()` / `getUTCMinutes()` in formatters, and do not build ad-hoc `Intl.DateTimeFormat` instances in render paths — reuse the module-scope `ZONED_PART_FORMATTERS` cache via `getZonedDate`. Per-venue timezone support is a future addition; until then keep `Europe/Amsterdam` as the single default.
- Keep badge primitives canonical via `libs/web/design-system/components/solidui/badge.tsx`; do not reintroduce duplicate `services/public-runtime/src/components/ui/Badge.tsx`.
- Keep `services/public-runtime/src/components/ui/Input.tsx` as the canonical app-level form field with label/hint/error layout; do not create a second input runtime.
- Reuse `services/public-runtime/src/lib/api/session.ts` for API auth policy (`requireAccessToken` / `requireAuthHeaders` / `requireAuthHeadersFromToken` / `authHeadersFromOptionalToken` / `optionalAuthHeadersFromToken`) instead of duplicating token/header guards across API modules.
- Keep draft metadata/filename normalization helpers in `services/public-runtime/src/lib/api/draftNormalization.ts`; keep `services/public-runtime/src/lib/api/drafts.ts` focused on transport endpoints and request wiring.
- Keep API client URL/header/response parsing helpers in `services/public-runtime/src/lib/api/clientRequestUtils.ts`; keep `services/public-runtime/src/lib/api/client.ts` focused on request orchestration, in-flight dedupe, and error mapping.
- Do not reintroduce frontend telemetry, GA, cookie-banner, or privacy-settings UI without an explicit product decision and a matching backend/schema plan.
- Keep event-detail cache state/batch-fetch/invalidation primitives consolidated in `services/public-runtime/src/lib/cache/eventDetailCache.ts`; keep `eventDetails.ts` as the public facade. Do not reintroduce separate `eventDetailCacheState.ts`, `eventDetailBatchFetcher.ts`, or `eventDetailInvalidationBus.ts` files.
- Keep landing event-list state single-sourced in `useLandingEventsData` (`services/public-runtime/src/pages/landing/useLandingEventsData.ts`) via `createResource`; do not reintroduce parallel `createStore` mirrors for the same payload.
- Keep landing city-context state/navigation in `services/public-runtime/src/pages/landing/useLandingCityContext.ts`; keep `Landing.tsx` focused on orchestration.
- Keep landing poster-event bridge (publish/delete refetch deferral, like/unlike forwarding) in `services/public-runtime/src/pages/landing/useLandingPosterEventBridge.ts`; keep `Landing.tsx` focused on orchestration.
- Keep landing session-like reconciliation (`profile` likes + optimistic session likes/unlikes) inline in `Landing.tsx`; do not reintroduce a separate `useSessionLikes` hook for this simple signal/effect pattern.
- Keep landing source/non-past/past/event-type-tab derivation and active-tab filtering in `useLandingEventFilters` colocated with `useLandingSearch` in `services/public-runtime/src/pages/landing/useLandingSearch.ts`; do not reintroduce a separate `useLandingEventFilters.ts` file.
- Featured events are not excluded from the poster grid; `useLandingEventFilters` returns tab-filtered events directly without featured dedupe.
- Keep the `isProfileComplete` pure utility function exported from `services/public-runtime/src/pages/landing/useOnboardingGate.ts`; keep the hook focused on gate logic and modal state.
- Keep Landing-to-events-section search state/actions grouped in the `search` model prop on `services/public-runtime/src/pages/landing/LandingEventsSection.tsx`; avoid reintroducing long top-level prop avalanches for search controls.
- Keep landing-page test fixtures/render setup in `services/public-runtime/src/test-utils/landing.ts` to avoid duplicate test builders.
- Keep `useCityInput` focused on city-state mutations; keep keyboard/DOM event handlers in consuming view components.
- Keep onboarding avatar modal/picker view pieces in `services/public-runtime/src/components/onboarding/*` and keep `OnboardingModal.tsx` orchestration-focused.
- Keep legal long-form static copy in `services/public-runtime/src/content/legal/*`; keep `src/pages/legal/Privacy.tsx` and `src/pages/legal/Terms.tsx` as thin route wrappers.
- **CLI docs data is imported from `@localpulse/cli/docs` — do not hand-roll CLI constants in the frontend.** The devdocs CLI tab (install/auth/publish/search/drafts/edit/config/charter) reads structured metadata (commands, flags, schema, audit, exit codes, env vars, `CLI_VERSION`) from `packages/lp-cli/src/docs/` via the `@localpulse/cli/*` path alias, and the editorial charter markdown via `@localpulse/cli/guides/draft-quality.md?raw`. If a CLI field is missing on `/dev`, add it to `packages/lp-cli/src/docs/commands.ts` — not here. Frontend-only devdocs copy (install bullets, MCP tool descriptions, FAQ answers) lives in `services/public-runtime/src/content/devdocs/{cliContent,mcpContent,types}.ts`. Never hardcode the CLI version string in the frontend — always read `CLI_VERSION` from `@/content/devdocs/cliContent`.
- Keep `src/pages/devdocs/DevDocs.tsx` focused on route orchestration and interactions; keep MCP-specific prose in `src/content/devdocs/mcpContent.ts`; keep CLI re-exports and frontend-only CLI copy in `src/content/devdocs/cliContent.ts`.
- Keep MCP token lifecycle and metadata formatting in `services/public-runtime/src/pages/devdocs/mcp/useMcpTokenManager.ts`; keep `src/pages/devdocs/DevDocs.tsx` focused on orchestration and rendering.
- Keep page-wide scrollspy/hash-section orchestration for the `/dev` page in `services/public-runtime/src/pages/devdocs/useDevDocsScrollSpy.ts`; keep `src/pages/devdocs/DevDocs.tsx` focused on route composition.
- Keep devdocs toggle-state signals and scroll-jump prevention in `services/public-runtime/src/pages/devdocs/useAdvancedSettings.ts`; keep `src/pages/devdocs/DevDocs.tsx` focused on orchestration.
- Keep shared devdocs primitives (`CodeSnippet`, `TokenSetupContent`, `SectionTitleRow`, `asYamlList`, `inlineCodeFromTicks`) in `services/public-runtime/src/pages/devdocs/DevDocsPrimitives.tsx`; keep MCP doc-section rendering (overview, quickstart, tools, workflows, FAQ) in `services/public-runtime/src/pages/devdocs/mcp/McpDocSections.tsx`; keep CLI doc-section rendering (install, auth, drafts, drafts-guide, drafts-lint, drafts-delete, publish, search, edit, config) in `services/public-runtime/src/pages/devdocs/cli/CliDocSections.tsx`; keep the full editorial charter render in `services/public-runtime/src/pages/devdocs/cli/CharterSection.tsx` (uses `renderCharterMarkdown` from `charterMarkdownRenderer.ts` and imports `CHARTER_MD` via `?raw` from the CLI package). Both section modules import shared primitives from `DevDocsPrimitives.tsx`; keep `src/pages/devdocs/DevDocs.tsx` as a thin orchestrator.
- Keep MCP deployment-environment types in `services/public-runtime/src/pages/devdocs/mcp/mcpDeploymentTypes.ts`; re-export from `DevDocs.tsx` for backward compatibility.
- Keep UploadModal success-step static copy in `services/public-runtime/src/content/upload/successContent.ts`; keep `StepSuccess.tsx` focused on presentation/actions.
- Keep PosterMediaGallery timer/index calculations in `services/public-runtime/src/components/posterMediaGalleryUtils.ts`; keep `PosterMediaGallery.tsx` focused on media rendering and event wiring.
- Keep PosterGrid pagination/masonry utility primitives in `services/public-runtime/src/components/posterGridUtils.ts`; keep `PosterGrid.tsx` focused on rendering and interaction wiring.
- Keep `EventPage.tsx` as a thin orchestrator (~240 LOC) that composes hooks and section components; never re-inline the hero or section JSX. Draft-aware memos (title, venue, dates, tags, pricing, embeds, etc.) live in `src/pages/event/useEventDraftViews.ts`. Inline media edit state (`inlineMedia`, `crop`, pre-save commit hook, init/reset effect) lives in `src/pages/event/useEventMediaEdit.ts`. Entity CRUD callbacks (add/patch/remove + posterId/token/refetch plumbing) live in `src/pages/event/useEntityMutations.ts`. The cross-hook reset fan-out uses a `resetHandlers: Array<() => void>` list in `EventPage.tsx`; do not reintroduce forward-referenced function hoisting for `resetEditState`. The "exit edit mode drops embed draft" effect lives inside `useEventPageEmbedDraft` (via its optional `isEditing` arg); do not duplicate it in `EventPage.tsx`.
- Keep hero JSX split across `src/pages/event/hero/*`: `EventPageHero.tsx` (layout shell), `EventPagePosterPanel.tsx` (view gallery vs edit primary + thumbnails + dropzone), `EventPageInfoPanel.tsx` (info column layout), and per-field components `EventPageDateRow.tsx` (owns `scheduleExpanded` + ScheduleRows list), `EventPageStatusFlagsRow.tsx`, `EventPageTitleField.tsx` (owns its own `originalTitleRef`), `EventPageVenueRow.tsx`, `EventPageEventTypeField.tsx`, `EventPageTagsField.tsx`, `EventPageDescriptionField.tsx`, `EventPagePricingField.tsx`, `EventPageTicketingInput.tsx`, `EventPageActionsRow.tsx`, plus the `StatusBadge.tsx` primitive. Every field component takes `Accessor<T>` props and callbacks — do not introduce context plumbing or pre-unwrap signals at the parent boundary.
- Keep about/program/people section JSX in `src/pages/event/sections/*`: `EventPageAboutSection.tsx`, `EventPageProgramSection.tsx`, `EventPagePeopleSection.tsx`, `EventPageEntitySheetOverlays.tsx` (one component replacing the two former `<EntitySheet>` overlays). Keep the Calendar/Crop/Lightbox/PreviewBar modal collection in `src/pages/event/EventPageModals.tsx`.
- Keep the "snapshot initial text + onCommit only when changed" pattern in `src/components/SnapshotContentEditable.tsx`; the About and Program editors both use it to avoid overwriting `null` lineup/description fields with `""` when the user focuses an empty editor. Do not reintroduce the inline IIFE pattern.
- Centralize shared modal/filter-chip/search-control CSS primitives and token usage in design-system styles; avoid component-specific duplication/hardcoded brand/focus values when touching related styles.
- Keep date-badge styling in `libs/web/design-system/styles/components/_date-badge.css`; avoid re-embedding date-badge selectors in `services/public-runtime/src/styles/index.css`.
- Keep footer component styling in `libs/web/design-system/styles/components/_footer.css`; avoid re-embedding footer selectors in `services/public-runtime/src/styles/index.css`.
- Keep site-header component styling in `libs/web/design-system/styles/components/_site-header.css`; avoid re-embedding header selectors in `services/public-runtime/src/styles/index.css`.
- Keep landing hero/layout styling in `libs/web/design-system/styles/components/_landing-hero.css`; avoid re-embedding hero/landing selectors in `services/public-runtime/src/styles/index.css`.
- Keep poster card/grid/carousel/venue/type-badge styling in `libs/web/design-system/styles/components/_poster-surfaces.css`; avoid re-embedding poster-surface selectors in `services/public-runtime/src/styles/index.css`.
- In Python frontend modules, only keep `from __future__ import annotations` when runtime-safe typing depends on postponed evaluation (for example unquoted forward references or `TYPE_CHECKING`-only type imports).

## Commands

- `cd services/public-runtime && bun run test:coverage`
- `cd services/public-runtime && bun run lint`

## Deep links

- `../../.agents/repo-context/frontend.md`
- `../../.agents/repo-context/index.md`
