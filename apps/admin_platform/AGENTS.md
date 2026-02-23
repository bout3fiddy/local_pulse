# Admin Platform Agent Notes

Use this file for work in `apps/admin_platform`.

## Guardrails

- Keep the stylesheet entrypoint at `apps/admin_platform/src/styles.css`.
- Import cross-app shared component/view CSS from `apps/design-system/styles/*`; do not duplicate shared component partials under `apps/admin_platform/src/styles/design-system/components/`.
- Keep modal-shell/search-modal primitives canonical in `apps/design-system/styles/components/_modal-shell.css` and `apps/design-system/styles/components/_search-modal.css`.

## Commands

- `cd apps/admin_platform && bun run build`
