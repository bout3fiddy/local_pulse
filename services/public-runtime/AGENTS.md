# Frontend Agent Notes

Use this file for work in `services/public-runtime`.

## Focus areas

- SPA UX/search flows, FastAPI frontend API routes, SEO/canonical rendering, and `/mcp-api` onboarding UX.

## Guardrails

- Keep event canonical URL behavior consistent between backend SEO builders and frontend slug utilities.
- Preserve JSON-LD escaping behavior in SEO HTML generation.
- Keep `services/public-runtime/scripts/*` aligned with toolchain wiring: `check-color-tokens.ts` and `check-ui-guardrails.ts` back `prek` frontend hooks and must cover shared design-system CSS under `libs/web/design-system/styles/*`.
- Reuse existing SolidUI/Kobalte wrapper components (for example `ModalShell`) instead of introducing direct raw dialog primitives in feature components.
- For `/mcp-api`, keep flat visual overrides and interaction behavior scoped to existing page-specific style selectors.
- Use `runWithoutScrollJump` patterns for click-driven state transitions on `/mcp-api` where browser scroll resets are known.
- Keep the global stylesheet entrypoint at `services/public-runtime/src/styles/index.css`; do not reintroduce root-level `services/public-runtime/src/styles.css`.
- Keep SolidUI bridge tokens and MCP flat-page utility rules in `services/public-runtime/src/styles/index.css`; do not reintroduce `services/public-runtime/src/styles-solidui.css`.
- Keep shared component/view CSS in `libs/web/design-system/styles/*` and import shared files from that location in `frontend`.
- Keep design-system component CSS single-sourced in `libs/web/design-system/styles/components/*`; do not reintroduce frontend-local copies under `services/public-runtime/src/styles/design-system/components/`.
- Do not reintroduce app-local copies for shared styles (`_auth`, `_autocomplete`, `_profile-menu`, `_consent-modal`, `_consent-banner`); keep those canonical in `libs/web/design-system/styles/components/`.
- Keep toast styling canonical in `libs/web/design-system/styles/components/_toast.css`; do not reintroduce app-local `src/styles/design-system/components/_toast.css`.
- Keep shared search-results base primitives canonical in `libs/web/design-system/styles/components/_search-results-base.css`; keep frontend search input/shimmer overrides in `libs/web/design-system/styles/components/_search-results.css`.
- Keep modal-shell/search-modal primitives canonical in `libs/web/design-system/styles/components/_modal-shell.css` and `libs/web/design-system/styles/components/_search-modal.css`; do not reintroduce app-local `_modal-shell.css`/`_search-modal.css` copies.
- Keep onboarding/avatar-crop primitives canonical in `libs/web/design-system/styles/components/_onboarding-modal.css` and `libs/web/design-system/styles/components/_avatar-crop-modal.css`; do not reintroduce app-local `_onboarding-modal.css` or `_avatar-crop-modal.css` copies.
- Keep legal long-form view styling canonical in `libs/web/design-system/styles/views/_legal.css`; do not reintroduce app-local `src/styles/design-system/views/_legal.css`.
- Keep toast renderer mounting app-level via `services/public-runtime/src/components/ui/AppToaster.tsx` in `services/public-runtime/src/components/layout/Layout.tsx`; avoid page-local `<Toaster>` mounts.
- Keep the canonical toast dispatch path in `services/public-runtime/src/lib/toast/runtime.ts`; treat `services/public-runtime/src/stores/toast.ts` as compatibility-only and do not reintroduce `ToastContainer.tsx` or parallel toast runtimes.
- Keep `services/public-runtime/src/components/ui/ModalShell.tsx` aligned with Kobalte-managed scroll locking (`preventScroll`); do not reintroduce manual `document.body.style.paddingRight` compensation logic.
- Keep `services/public-runtime/src/components/AuthModal.tsx` directly composed on `ModalShell` (`Dialog` header primitives) rather than reintroducing a `BaseModal` wrapper for auth-only modal flow.
- Keep `services/public-runtime/src/components/ConsentModal.tsx` directly composed on `ModalShell` rather than routing through `BaseModal`; preserve existing footer action layout and scrollable body behavior.
- Keep `services/public-runtime/src/components/ShareModal.tsx` directly composed on `ModalShell` rather than routing through `BaseModal`; preserve existing share-option action wiring and copy-link feedback behavior.
- Keep `services/public-runtime/src/components/OnboardingModal.tsx` directly composed on `ModalShell` rather than routing through `BaseModal`; preserve crop-modal close-guard behavior and onboarding footer action layout.
- Keep pure UploadModal media/draft state normalization helpers in `services/public-runtime/src/components/UploadModal/uploadStateUtils.ts`; keep `useUploadModalState.ts` focused on orchestration.
- Keep UploadModal preview-hash state and published-poster optimistic-delete state in `services/public-runtime/src/components/UploadModal/useUploadPreviewState.ts` and `services/public-runtime/src/components/UploadModal/usePublishedPostersState.ts`; keep `useUploadModalState.ts` orchestration-focused.
- Keep UploadModal media-mutation and draft-media persistence actions in `services/public-runtime/src/components/UploadModal/useUploadMediaActions.ts`; keep `useUploadModalState.ts` focused on flow orchestration.
- Keep UploadModal processing/start-upload orchestration in `services/public-runtime/src/components/UploadModal/useUploadProcessActions.ts`; keep `useUploadModalState.ts` focused on modal lifecycle and cross-hook wiring.
- Keep UploadModal draft selection/retry/delete/publish-preview orchestration in `services/public-runtime/src/components/UploadModal/useUploadDraftActions.ts`; keep `useUploadModalState.ts` focused on modal lifecycle and hook composition.
- Keep UploadModal progress-step upload/polling side effects in `services/public-runtime/src/components/UploadModal/useUploadProgressFlow.ts`; keep `StepProgress.tsx` focused on presentation.
- Keep UploadModal metadata-step autosave/draft persistence policy in `services/public-runtime/src/components/UploadModal/useUploadMetadataDraftState.ts`; keep `StepMetadata.tsx` focused on form rendering and field handlers.
- Keep frontend SolidUI consumption on the design-system import surface (`@design-system/components/solidui/*`); preserve `services/public-runtime/src/components/solidui/*` as implementation modules until standalone package extraction is complete.
- Keep `services/public-runtime/src/components/ui/Button.tsx` as a compatibility facade over `libs/web/design-system/components/solidui/button.tsx`; preserve legacy variant contracts there instead of creating parallel button primitives.
- Use `services/public-runtime/src/components/ui/Button.tsx` (`variant=\"icon\"`) for icon-button interactions; do not reintroduce `services/public-runtime/src/components/ui/IconButton.tsx`.
- Keep badge primitives canonical via `libs/web/design-system/components/solidui/badge.tsx`; do not reintroduce duplicate `services/public-runtime/src/components/ui/Badge.tsx`.
- Keep `services/public-runtime/src/components/ui/Input.tsx` as a compatibility facade over `libs/web/design-system/components/solidui/input.tsx`; preserve legacy label/hint/error behavior there instead of creating a second input runtime.
- Reuse `services/public-runtime/src/lib/api/session.ts` for API auth policy (`requireAccessToken` / `requireAuthHeaders` / `requireAuthHeadersFromToken` / `authHeadersFromOptionalToken` / `optionalAuthHeadersFromToken`) instead of duplicating token/header guards across API modules.
- Keep draft metadata/filename normalization helpers in `services/public-runtime/src/lib/api/draftNormalization.ts`; keep `services/public-runtime/src/lib/api/drafts.ts` focused on transport endpoints and request wiring.
- Keep API client URL/header/response parsing helpers in `services/public-runtime/src/lib/api/clientRequestUtils.ts`; keep `services/public-runtime/src/lib/api/client.ts` focused on request orchestration, in-flight dedupe, and error mapping.
- Keep product-telemetry transport helpers and request types in `services/public-runtime/src/lib/api/telemetry.ts`; keep `services/public-runtime/src/lib/api/events.ts` focused on event/poster API concerns.
- Keep telemetry browser/route/UTM context derivation in `services/public-runtime/src/lib/telemetryContext.ts` and payload-building policy in `services/public-runtime/src/lib/telemetryPayloadBuilder.ts`; keep `services/public-runtime/src/lib/telemetry.ts` focused on consent gating and payload submission.
- Keep event-detail cache state/batch-fetch/invalidation primitives in `services/public-runtime/src/lib/cache/eventDetailCacheState.ts`, `services/public-runtime/src/lib/cache/eventDetailBatchFetcher.ts`, and `services/public-runtime/src/lib/cache/eventDetailInvalidationBus.ts`; keep `eventDetails.ts` as the public facade.
- Keep ShareModal styling colocated in `services/public-runtime/src/components/ShareModal.tsx`; do not reintroduce detached `_share-modal.css` selectors.
- Keep ShareModal platform metadata and static copy in `services/public-runtime/src/content/share/shareModalContent.ts`; keep `ShareModal.tsx` focused on interaction handlers.
- Keep `EventExpansion` domain/state logic in `services/public-runtime/src/components/EventExpansion.hooks.ts`; keep `EventExpansion.tsx` focused on view composition.
- Keep EventExpansion clip/secondary-UI animation helpers in `services/public-runtime/src/components/eventExpansionAnimationUtils.ts`; keep `EventExpansion.tsx` focused on animation orchestration and rendering.
- Keep EventExpansion animation runtime on `animateCssProperties` in `services/public-runtime/src/components/eventExpansionAnimationUtils.ts`; do not reintroduce `animejs` as a parallel animation engine.
- Keep landing/event-expansion orchestration free of no-op chunk-loader plumbing; only add `loadExpansionChunk` paths when an actual lazy boundary exists.
- Keep landing event-list state single-sourced in `useLandingEventsData` (`services/public-runtime/src/pages/landing/useLandingEventsData.ts`) via `createResource`; do not reintroduce parallel `createStore` mirrors for the same payload.
- Keep landing city-context state/navigation in `services/public-runtime/src/pages/landing/useLandingCityContext.ts`; keep `Landing.tsx` focused on orchestration.
- Keep landing poster-event bridge (publish/delete refetch deferral, like/unlike forwarding) in `services/public-runtime/src/pages/landing/useLandingPosterEventBridge.ts`; keep `Landing.tsx` focused on orchestration.
- Keep landing session-like reconciliation (`profile` likes + optimistic session likes/unlikes) in `services/public-runtime/src/pages/landing/useSessionLikes.ts`; keep `Landing.tsx` focused on orchestration.
- Keep landing source/non-past/past/event-type-tab derivation and active-tab filtering in `services/public-runtime/src/pages/landing/useLandingEventFilters.ts`; keep `Landing.tsx` focused on orchestration wiring.
- Keep landing featured/grid dedupe policy in `useLandingEventFilters` (`featuredPosterIds` + `excludeFeaturedPosterIds`) driven by `showHero` in `Landing.tsx`; preserve featured items in search/non-hero contexts and avoid dedupe when it would collapse pagination visibility.
- Keep Landing-to-events-section search state/actions grouped in the `search` model prop on `services/public-runtime/src/pages/landing/LandingEventsSection.tsx`; avoid reintroducing long top-level prop avalanches for search controls.
- Keep landing-page test fixtures/render setup in `services/public-runtime/src/test-utils/landing.ts` to avoid duplicate test builders.
- Keep `useCityInput` focused on city-state mutations; keep keyboard/DOM event handlers in consuming view components.
- Keep onboarding avatar modal/picker view pieces in `services/public-runtime/src/components/onboarding/*` and keep `OnboardingModal.tsx` orchestration-focused.
- Keep legal long-form static copy in `services/public-runtime/src/content/legal/*`; keep `src/pages/Privacy.tsx` and `src/pages/Terms.tsx` as thin route wrappers.
- Keep MCP documentation copy/tables/snippet catalogs in `services/public-runtime/src/content/mcp/referenceContent.ts`; keep `src/pages/MCPConnect.tsx` focused on route orchestration and interactions.
- Keep MCP token lifecycle and metadata formatting in `services/public-runtime/src/pages/mcp/useMcpTokenManager.ts`; keep `src/pages/MCPConnect.tsx` focused on orchestration and rendering.
- Keep MCP scrollspy/hash-section orchestration in `services/public-runtime/src/pages/mcp/useMcpScrollSpy.ts`; keep `src/pages/MCPConnect.tsx` focused on route composition.
- Keep MCP toggle-state signals and scroll-jump prevention in `services/public-runtime/src/pages/mcp/useAdvancedSettings.ts`; keep `src/pages/MCPConnect.tsx` focused on orchestration.
- Keep MCP doc-section rendering (overview, quickstart, auth, transport, tools, workflows, limits, errors, security, FAQ), `CodeSnippet`, `TokenSetupContent`, and inline-code/YAML-list utilities in `services/public-runtime/src/pages/mcp/McpSections.tsx`; keep `src/pages/MCPConnect.tsx` as a thin orchestrator.
- Keep MCP deployment-environment types in `services/public-runtime/src/pages/mcp/mcpDeploymentTypes.ts`; re-export from `MCPConnect.tsx` for backward compatibility.
- Keep UploadModal success-step static copy in `services/public-runtime/src/content/upload/successContent.ts`; keep `StepSuccess.tsx` focused on presentation/actions.
- Keep PulseScriptRenderer sanitizer/embed static config in `services/public-runtime/src/content/pulse-script/rendererConfig.ts`; keep `PulseScriptRenderer.tsx` focused on rendering and interaction wiring.
- Keep PulseScript markdown renderer parser-adapter wrappers in `services/public-runtime/src/lib/pulse-script/rendererParserAdapters.ts`; keep `renderer.ts` focused on rendering rules/output formatting.
- Keep PosterMediaGallery timer/index calculations in `services/public-runtime/src/components/posterMediaGalleryUtils.ts`; keep `PosterMediaGallery.tsx` focused on media rendering and event wiring.
- Keep PosterGrid pagination/masonry utility primitives in `services/public-runtime/src/components/posterGridUtils.ts`; keep `PosterGrid.tsx` focused on rendering and interaction wiring.
- Centralize shared modal/filter-chip/search-control CSS primitives and token usage in design-system styles; avoid component-specific duplication/hardcoded brand/focus values when touching related styles.
- Keep date-badge styling in `libs/web/design-system/styles/components/_date-badge.css`; avoid re-embedding date-badge selectors in `services/public-runtime/src/styles/index.css`.
- Keep featured-carousel component styling in `libs/web/design-system/styles/components/_featured-carousel.css`; avoid re-embedding featured-carousel selectors in `services/public-runtime/src/styles/index.css`.
- Keep footer component styling in `libs/web/design-system/styles/components/_footer.css`; avoid re-embedding footer selectors in `services/public-runtime/src/styles/index.css`.
- Keep site-header component styling in `libs/web/design-system/styles/components/_site-header.css`; avoid re-embedding header selectors in `services/public-runtime/src/styles/index.css`.
- Keep event-expansion shell/action/close-button styling in `libs/web/design-system/styles/components/_event-expansion.css`; avoid re-embedding expansion selectors in `services/public-runtime/src/styles/index.css`.
- Keep landing hero/layout styling in `libs/web/design-system/styles/components/_landing-hero.css`; avoid re-embedding hero/landing selectors in `services/public-runtime/src/styles/index.css`.
- Keep poster card/grid/carousel/venue/type-badge styling in `libs/web/design-system/styles/components/_poster-surfaces.css`; avoid re-embedding poster-surface selectors in `services/public-runtime/src/styles/index.css`.
- Keep PulseScript-rendered markdown styling in `libs/web/design-system/styles/components/_pulse-script-rendered.css`; avoid re-embedding pulse-script selectors in `services/public-runtime/src/styles/index.css`.
- In Python frontend modules, only keep `from __future__ import annotations` when runtime-safe typing depends on postponed evaluation (for example unquoted forward references or `TYPE_CHECKING`-only type imports).

## Commands

- `cd services/public-runtime && bun run test:coverage`
- `cd services/public-runtime && bun run lint`

## Deep links

- `../../.agents/repo-context/frontend.md`
- `../../.agents/repo-context/index.md`
