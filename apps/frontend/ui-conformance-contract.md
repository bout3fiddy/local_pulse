# UI Conformance Contract

This document defines guardrails that keep UI components consistent, accessible, and drift-resistant.

## Modal rules
- All modals MUST use `BaseModal` or `ModalShell`.
- Raw `@kobalte/core/dialog` imports are only allowed in the approved allowlist (see `apps/frontend/scripts/check-ui-guardrails.ts`).
- Nested modals must use `ModalShell` with `zIndexVar="--z-modal-nested"`.

## CSS rules
- Do not use `!important`. Use component scoping, variants, or CSS variables instead.
- Modal overlays and containers must use semantic classes (`.modal-overlay`, `.modal-container`).

## Interaction rules
- Icon-only buttons must use the `IconButton` primitive.
- Do not wrap `<Button>` inside `<a>`; use `Button` with `as="a"` when needed.
- All interactive elements must have `:focus-visible` styles.
