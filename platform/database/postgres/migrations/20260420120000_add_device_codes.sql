-- RFC 8628 device authorization grant — `device_codes` table.
--
-- Powers `localpulse auth login --device`: the CLI POSTs `/api/auth/device/code`
-- to insert a row in `pending`, polls `/api/auth/device/token` until status flips
-- to `approved`, then claims the resulting `lp_cli_*` token. The browser-side
-- `/api/auth/device/approve` flips `pending` → `approved` after Hanko-authenticated
-- click. One-shot: each row goes pending → approved → consumed (or denied/expired).

CREATE TABLE IF NOT EXISTS public.device_codes (
    -- Opaque 256-bit hex; the CLI keeps this and never shows it to the operator.
    device_code         TEXT PRIMARY KEY,
    -- 8-char Crockford base32 (no 0/O/1/I); printed by the CLI, typed by the operator.
    user_code           TEXT NOT NULL,
    status              TEXT NOT NULL DEFAULT 'pending'
        CHECK (status IN ('pending', 'approved', 'consumed', 'denied', 'expired')),
    -- Bound at approval; the resulting CLI token inherits this user's permissions.
    bound_user_id       UUID,
    -- Bound at claim (when /token mints the CLI token); SET NULL if the token
    -- is later revoked from the /dev token list.
    bound_token_id      UUID REFERENCES public.mcp_api_tokens(id) ON DELETE SET NULL,
    -- Recorded for the token's `name` field ("device:<user-agent>") so the user
    -- can identify the CLI in the /dev token list.
    client_user_agent   TEXT,
    created_at          TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at          TIMESTAMPTZ NOT NULL,
    approved_at         TIMESTAMPTZ,
    consumed_at         TIMESTAMPTZ,
    -- Updated on every poll so the route can enforce RFC 8628 § 3.5 `slow_down`.
    last_polled_at      TIMESTAMPTZ
);

-- Fast lookup by `user_code` for the approval route, but only for live grants.
-- Multiple expired rows can share the same user_code over time without
-- collision worry.
CREATE UNIQUE INDEX IF NOT EXISTS idx_device_codes_pending_user_code
    ON public.device_codes(user_code) WHERE status = 'pending';

-- Lazy expiry-on-read: routes scan rows past expires_at and mark them expired.
CREATE INDEX IF NOT EXISTS idx_device_codes_expires_at
    ON public.device_codes(expires_at);
