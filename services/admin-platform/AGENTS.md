# Admin Platform Agent Notes

Use this file for work in `services/admin-platform`.

## Guardrails

- Keep the stylesheet entrypoint at `services/admin-platform/src/styles.css`.
- Import cross-app shared component/view CSS from `libs/web/design-system/styles/*`; do not duplicate shared component partials under `services/admin-platform/src/styles/design-system/components/`.
- Keep toast styling canonical in `libs/web/design-system/styles/components/_toast.css`; do not reintroduce app-local `src/styles/design-system/components/_toast.css`.
- Keep shared search-results base primitives canonical in `libs/web/design-system/styles/components/_search-results-base.css`; keep admin-only clear-button styling in `services/admin-platform/src/styles/design-system/components/_search-results.css`.
- Keep modal-shell/search-modal primitives canonical in `libs/web/design-system/styles/components/_modal-shell.css` and `libs/web/design-system/styles/components/_search-modal.css`.
- Keep onboarding/avatar-crop primitives canonical in `libs/web/design-system/styles/components/_onboarding-modal.css` and `libs/web/design-system/styles/components/_avatar-crop-modal.css`.
- Keep legal view styling canonical in `libs/web/design-system/styles/views/_legal.css`; do not reintroduce app-local `src/styles/design-system/views/_legal.css`.
- Keep modal scroll-lock behavior primitive-driven (Kobalte/`ModalShell`); do not reintroduce `body.modal-open` global class toggling.
- In Python admin modules, only keep `from __future__ import annotations` when runtime-safe typing depends on postponed evaluation (for example unquoted forward references or `TYPE_CHECKING`-only type imports).

## Commands

- `cd services/admin-platform && bun run build`
- Admin analytics Python tests are currently flat under `tests/admin_platform/` (not nested by module path); use explicit test file paths when running targeted suites.
